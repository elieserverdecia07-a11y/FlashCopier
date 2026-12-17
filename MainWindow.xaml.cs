using System.Collections.ObjectModel;
using System.Diagnostics;
using System.IO;
using System.Windows;
using System.Windows.Input;
using System.Windows.Threading;
using FlashCopier.Models;
using FlashCopier.Services;
using Microsoft.Win32;

namespace FlashCopier;

public partial class MainWindow : Window
{
    private readonly SettingsService _settingsService = new();
    private readonly PresetService _presetService = new();
    private readonly NotificationService _notificationService = new();
    private readonly DeviceWatcherService _deviceWatcher = new();
    private readonly TransferEngineService _transferEngine = new();
    private readonly DispatcherTimer _ramTimer = new() { Interval = TimeSpan.FromSeconds(1) };
    private readonly WindowSettings _settings;

    private readonly List<string> _queuedPaths = new();
    private readonly List<PresetBatch> _presets = new();
    private List<TransferFileItem> _collectedFiles = new();
    private TrayIconService? _trayIcon;
    private bool _isCopying;
    private bool _allowActualExit;

    public ObservableCollection<ConnectedDevice> Devices { get; } = new();
    private string _nextDockSide = "Right";

    public MainWindow()
    {
        InitializeComponent();
        DevicesListControl.ItemsSource = Devices;

        _settings = _settingsService.Load();
        Height = _settings.Height;
        Width = _settings.IsCompact ? _settings.CompactWidth : _settings.NormalWidth;
        _nextDockSide = _settings.LastDockSide == "Right" ? "Left" : "Right";

        ApplyCompactVisualState(isHovering: false);
        ReloadPresetCombo(selectName: null);

        _deviceWatcher.DeviceConnected += OnDeviceConnected;
        _deviceWatcher.DeviceDisconnected += OnDeviceDisconnected;
        _deviceWatcher.DevicesUpdated += UpdateCounters;

        _deviceWatcher.AttachToWindow(this);
        ReloadDevices(notifyNewArrivals: false);
        RefreshQueueSummary();

        _ramTimer.Tick += (_, _) => UpdateRamIndicator();
        _ramTimer.Start();
        UpdateRamIndicator();

        _trayIcon = new TrayIconService(this, ExitApplicationCompletely);
        _trayIcon.Initialize("FlashCopier - Residente");
    }

    private void ReloadPresetCombo(string? selectName)
    {
        _presets.Clear();
        _presets.AddRange(_presetService.LoadAll());
        CmbPresets.ItemsSource = null;
        CmbPresets.ItemsSource = _presets.Select(p => p.Name).ToList();
        if (!string.IsNullOrWhiteSpace(selectName))
            CmbPresets.Text = selectName;
    }

    private void BtnSavePreset_Click(object sender, RoutedEventArgs e)
    {
        string name = (CmbPresets.Text ?? string.Empty).Trim();
        if (string.IsNullOrWhiteSpace(name) || name == "Nombre del lote...")
        {
            TxtStatusBar.Text = "Escribe un nombre para el lote";
            return;
        }
        if (_queuedPaths.Count == 0)
        {
            TxtStatusBar.Text = "Agrega archivos o carpetas antes de guardar el lote";
            return;
        }

        var existing = _presets.FirstOrDefault(p => string.Equals(p.Name, name, StringComparison.OrdinalIgnoreCase));
        if (existing is not null)
            existing.Paths = _queuedPaths.Distinct(StringComparer.OrdinalIgnoreCase).ToList();
        else
            _presets.Add(new PresetBatch { Name = name, Paths = _queuedPaths.Distinct(StringComparer.OrdinalIgnoreCase).ToList() });

        _presetService.SaveAll(_presets);
        ReloadPresetCombo(selectName: name);
        TxtStatusBar.Text = $"Lote guardado: {name}";
    }

    private void BtnLoadPreset_Click(object sender, RoutedEventArgs e)
    {
        string name = (CmbPresets.SelectedItem as string ?? CmbPresets.Text ?? string.Empty).Trim();
        var preset = _presets.FirstOrDefault(p => string.Equals(p.Name, name, StringComparison.OrdinalIgnoreCase));
        if (preset is null)
        {
            TxtStatusBar.Text = "Selecciona o escribe un lote existente";
            return;
        }

        _queuedPaths.Clear();
        foreach (var path in preset.Paths)
        {
            if (File.Exists(path) || Directory.Exists(path))
                _queuedPaths.Add(path);
        }

        RefreshQueueSummary();
        TxtStatusBar.Text = $"Lote cargado: {preset.Name}";
    }

    private void BtnDeletePreset_Click(object sender, RoutedEventArgs e)
    {
        string name = (CmbPresets.SelectedItem as string ?? CmbPresets.Text ?? string.Empty).Trim();
        var preset = _presets.FirstOrDefault(p => string.Equals(p.Name, name, StringComparison.OrdinalIgnoreCase));
        if (preset is null)
        {
            TxtStatusBar.Text = "No se encontró el lote a borrar";
            return;
        }

        _presets.Remove(preset);
        _presetService.SaveAll(_presets);
        ReloadPresetCombo(selectName: string.Empty);
        TxtStatusBar.Text = $"Lote eliminado: {name}";
    }

    private void BtnAddFiles_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFileDialog { Multiselect = true, Title = "Seleccionar archivos para transferir" };
        if (dialog.ShowDialog() == true)
        {
            foreach (var file in dialog.FileNames)
                if (!_queuedPaths.Contains(file, StringComparer.OrdinalIgnoreCase)) _queuedPaths.Add(file);
            RefreshQueueSummary();
        }
    }

    private void BtnAddFolder_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFolderDialog { Multiselect = true, Title = "Seleccionar carpeta para transferir" };
        if (dialog.ShowDialog() == true)
        {
            foreach (var folder in dialog.FolderNames)
                if (!_queuedPaths.Contains(folder, StringComparer.OrdinalIgnoreCase)) _queuedPaths.Add(folder);
            RefreshQueueSummary();
        }
    }

    private void BtnClearQueue_Click(object sender, RoutedEventArgs e)
    {
        if (_isCopying) return;
        _queuedPaths.Clear();
        RefreshQueueSummary();
    }

    private void RefreshQueueSummary()
    {
        _collectedFiles = _transferEngine.CollectFiles(_queuedPaths);
        long totalBytes = _collectedFiles.Sum(f => f.SizeBytes);
        double mb = totalBytes / (1024.0 * 1024.0);
        string sizeText = mb >= 1024 ? $"{mb / 1024.0:0.00} GB" : $"{mb:0.0} MB";
        TxtQueueSummary.Text = $"Cola: {_collectedFiles.Count} archivos ({sizeText})";
    }

    private async void BtnStartCopy_Click(object sender, RoutedEventArgs e)
    {
        if (_isCopying) return;
        var targets = Devices.Where(d => d.IsSelected).ToList();
        if (targets.Count == 0) { TxtStatusBar.Text = "Selecciona al menos un dispositivo destino"; return; }
        RefreshQueueSummary();
        if (_collectedFiles.Count == 0) { TxtStatusBar.Text = "Agrega archivos o carpetas antes de copiar"; return; }

        _isCopying = true;
        BtnStartCopy.IsEnabled = false;
        BtnPauseResume.IsEnabled = true;
        BtnPauseResume.Content = "Pausar";
        BtnCancelCopy.IsEnabled = true;
        TxtStatusBar.Text = $"Copiando a {targets.Count} dispositivo(s)...";
        try
        {
            await Task.WhenAll(targets.Select(dev => _transferEngine.CopyToDeviceAsync(dev, _collectedFiles)));
            TxtStatusBar.Text = "Transferencia finalizada";
        }
        finally
        {
            _isCopying = false;
            BtnStartCopy.IsEnabled = true;
            BtnPauseResume.IsEnabled = false;
            BtnPauseResume.Content = "Pausar";
            BtnCancelCopy.IsEnabled = false;
        }
    }

    private void BtnPauseResume_Click(object sender, RoutedEventArgs e)
    {
        if (!_transferEngine.HasActiveTransfers(Devices)) return;
        _transferEngine.TogglePauseAll(Devices);
        bool isPaused = _transferEngine.AnyPaused(Devices);
        BtnPauseResume.Content = isPaused ? "Reanudar" : "Pausar";
        TxtStatusBar.Text = isPaused ? "Transferencias pausadas" : "Transferencias reanudadas";
    }

    private void BtnCancelCopy_Click(object sender, RoutedEventArgs e)
    {
        if (!_transferEngine.HasActiveTransfers(Devices)) return;
        _transferEngine.CancelAll(Devices);
        BtnPauseResume.Content = "Pausar";
        BtnPauseResume.IsEnabled = false;
        BtnCancelCopy.IsEnabled = false;
        TxtStatusBar.Text = "Cancelando transferencias...";
    }

    private void UpdateRamIndicator()
    {
        try
        {
            using var proc = Process.GetCurrentProcess();
            double appMb = proc.WorkingSet64 / (1024.0 * 1024.0);
            TxtRamUsage.Text = $"RAM: {appMb:0.0} MB";
        }
        catch { TxtRamUsage.Text = "RAM: --"; }
    }

    private void ReloadDevices(bool notifyNewArrivals)
    {
        var prev = Devices.Where(d => d.IsSelected).Select(d => d.DeviceId).ToHashSet(StringComparer.OrdinalIgnoreCase);
        var scanned = _deviceWatcher.ScanCurrentDevices(notifyNewArrivals);
        Devices.Clear();
        foreach (var item in scanned)
        {
            if (prev.Contains(item.DeviceId)) item.IsSelected = true;
            Devices.Add(item);
        }
        UpdateCounters();
    }

    private void OnDeviceConnected(ConnectedDevice device) => Application.Current.Dispatcher.Invoke(() =>
    {
        _notificationService.ShowDeviceConnected(device.DisplayName, device.SpaceSummary);
        TxtStatusBar.Text = $"Conectado: {device.DisplayName}";
    });

    private void OnDeviceDisconnected(string deviceId) => Application.Current.Dispatcher.Invoke(() =>
        TxtStatusBar.Text = $"Desconectado: {deviceId}");

    private void DeviceCheckBox_Changed(object sender, RoutedEventArgs e) => UpdateCounters();

    private void BtnToggleSelectAll_Click(object sender, RoutedEventArgs e)
    {
        if (Devices.Count == 0) return;
        bool next = !Devices.All(d => d.IsSelected);
        foreach (var dev in Devices) dev.IsSelected = next;
        UpdateCounters();
    }

    private void BtnRefreshDevices_Click(object sender, RoutedEventArgs e)
    {
        ReloadDevices(notifyNewArrivals: false);
        TxtStatusBar.Text = "Unidades actualizadas";
    }

    private void UpdateCounters()
    {
        int total = Devices.Count;
        int sel = Devices.Count(d => d.IsSelected);
        TxtSelectionCounter.Text = $"{sel}/{total}";
        _trayIcon?.UpdateTooltip($"FlashCopier - {total} dispositivo(s)");
    }

    private void TopBar_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        if (e.ChangedButton == MouseButton.Left)
        {
            if (WindowState == WindowState.Maximized) WindowState = WindowState.Normal;
            DragMove();
        }
    }

    private void BtnCompact_Click(object sender, RoutedEventArgs e)
    {
        if (!_settings.IsCompact)
        {
            if (WindowState == WindowState.Maximized) WindowState = WindowState.Normal;
            _settings.NormalWidth = ActualWidth > _settings.CompactWidth ? ActualWidth : _settings.NormalWidth;
            _settings.IsCompact = true;
            Width = _settings.CompactWidth;
        }
        else { _settings.IsCompact = false; Width = _settings.NormalWidth; }

        if (Math.Abs((Left + Width) - SystemParameters.WorkArea.Right) < 5)
            Left = SystemParameters.WorkArea.Right - Width;

        ApplyCompactVisualState(isHovering: true);
        _settingsService.Save(_settings);
    }

    private void BtnDock_Click(object sender, RoutedEventArgs e)
    {
        if (WindowState == WindowState.Maximized) WindowState = WindowState.Normal;
        var wa = SystemParameters.WorkArea;
        Top = wa.Top; Height = wa.Height;
        if (_nextDockSide == "Right") { Left = wa.Right - Width; _settings.LastDockSide = "Right"; _nextDockSide = "Left"; }
        else { Left = wa.Left; _settings.LastDockSide = "Left"; _nextDockSide = "Right"; }
        _settings.Height = Height;
        _settingsService.Save(_settings);
    }

    private void Window_MouseEnter(object sender, System.Windows.Input.MouseEventArgs e) { if (_settings.IsCompact) ApplyCompactVisualState(true); }
    private void Window_MouseLeave(object sender, System.Windows.Input.MouseEventArgs e) { if (_settings.IsCompact) ApplyCompactVisualState(false); }

    private void ApplyCompactVisualState(bool isHovering)
    {
        if (!_settings.IsCompact)
        {
            BtnCompact.Visibility = BtnDock.Visibility = BtnMinimize.Visibility = BtnMaximize.Visibility = BtnClose.Visibility = Visibility.Visible;
            return;
        }
        var vis = isHovering ? Visibility.Visible : Visibility.Collapsed;
        BtnCompact.Visibility = BtnDock.Visibility = BtnMinimize.Visibility = BtnClose.Visibility = vis;
        BtnMaximize.Visibility = Visibility.Collapsed;
    }

    private void BtnMinimize_Click(object sender, RoutedEventArgs e) => WindowState = WindowState.Minimized;
    private void BtnMaximize_Click(object sender, RoutedEventArgs e) { if (!_settings.IsCompact) WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized; }
    private void BtnClose_Click(object sender, RoutedEventArgs e) => Close();

    private void ExitApplicationCompletely()
    {
        _allowActualExit = true;
        Application.Current.Dispatcher.Invoke(() => Close());
    }

    private void MainWindow_Closing(object sender, System.ComponentModel.CancelEventArgs e)
    {
        if (!_allowActualExit)
        {
            e.Cancel = true;
            SaveWindowState();
            _trayIcon?.HideMainWindow();
            TxtStatusBar.Text = "Residente en bandeja";
            return;
        }
        _ramTimer.Stop();
        foreach (var dev in Devices) _transferEngine.Cancel(dev);
        _deviceWatcher.Detach();
        SaveWindowState();
        _trayIcon?.Dispose();
        _trayIcon = null;
    }

    private void SaveWindowState()
    {
        if (WindowState == WindowState.Normal)
        {
            _settings.Height = ActualHeight;
            if (_settings.IsCompact) _settings.CompactWidth = ActualWidth;
            else _settings.NormalWidth = ActualWidth;
        }
        _settingsService.Save(_settings);
    }
}
