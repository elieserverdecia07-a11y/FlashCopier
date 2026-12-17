using System.ComponentModel;
using System.IO;
using System.Runtime.CompilerServices;
using System.Threading;

namespace FlashCopier.Models;

public sealed class ConnectedDevice : INotifyPropertyChanged
{
    private bool _isSelected;
    private string _label;
    private long _totalBytes;
    private long _freeBytes;
    private double _speedMBps;
    private int _progressPercent;
    private string _elapsedTime = "00:00:00";
    private string _statusText = "Listo";

    public ConnectedDevice(
        string deviceId,
        string rootOrDisplayPath,
        string label,
        DriveType driveType,
        long totalBytes,
        long freeBytes,
        bool isFileSystem = true,
        bool isMobileMtp = false,
        object? shellFolder = null)
    {
        DeviceId = deviceId;
        RootPath = rootOrDisplayPath;
        DriveType = driveType;
        IsFileSystem = isFileSystem;
        IsMobileMtp = isMobileMtp;
        ShellFolder = shellFolder;
        _label = string.IsNullOrWhiteSpace(label) ? "Dispositivo" : label;
        _totalBytes = Math.Max(0, totalBytes);
        _freeBytes = Math.Max(0, freeBytes);
    }

    public string DeviceId { get; }
    public string RootPath { get; }
    public DriveType DriveType { get; }
    public bool IsFileSystem { get; }
    public bool IsMobileMtp { get; }
    public object? ShellFolder { get; }

    public string DisplayName => IsMobileMtp
        ? Label
        : $"{RootPath.TrimEnd('\\')} {Label}";

    public string Label
    {
        get => _label;
        set { if (_label != value) { _label = value; OnPropertyChanged(); OnPropertyChanged(nameof(DisplayName)); } }
    }

    public long TotalBytes
    {
        get => _totalBytes;
        set { if (_totalBytes != value) { _totalBytes = Math.Max(0, value); OnPropertyChanged(); OnPropertyChanged(nameof(SpaceSummary)); } }
    }

    public long FreeBytes
    {
        get => _freeBytes;
        set { if (_freeBytes != value) { _freeBytes = Math.Max(0, value); OnPropertyChanged(); OnPropertyChanged(nameof(SpaceSummary)); } }
    }

    public long UsedBytes => Math.Max(0, TotalBytes - FreeBytes);

    public string SpaceSummary
    {
        get
        {
            if (TotalBytes > 0)
                return $"{FormatBytes(UsedBytes)} / {FormatBytes(TotalBytes)}";

            return IsMobileMtp ? "Almacenamiento MTP" : "Capacidad no disponible";
        }
    }

    public bool IsSelected
    {
        get => _isSelected;
        set { if (_isSelected != value) { _isSelected = value; OnPropertyChanged(); } }
    }

    public double SpeedMBps
    {
        get => _speedMBps;
        set { if (Math.Abs(_speedMBps - value) > 0.01) { _speedMBps = value; OnPropertyChanged(); OnPropertyChanged(nameof(SpeedText)); } }
    }

    public string SpeedText => $"{SpeedMBps:0.0} MB/s";

    public int ProgressPercent
    {
        get => _progressPercent;
        set { if (_progressPercent != value) { _progressPercent = Math.Clamp(value, 0, 100); OnPropertyChanged(); } }
    }

    public string ElapsedTime
    {
        get => _elapsedTime;
        set { if (_elapsedTime != value) { _elapsedTime = value; OnPropertyChanged(); } }
    }

    public string StatusText
    {
        get => _statusText;
        set { if (_statusText != value) { _statusText = value; OnPropertyChanged(); } }
    }

    public string TypeBadge
    {
        get
        {
            if (IsMobileMtp) return "MTP";
            return DriveType switch
            {
                DriveType.Removable => "USB",
                DriveType.Fixed => "Disco",
                DriveType.CDRom => "CD/DVD",
                DriveType.Network => "Red",
                _ => "Unidad"
            };
        }
    }

    public CancellationTokenSource? Cancellation { get; set; }
    public ManualResetEventSlim PauseGate { get; } = new(initialState: true);

    private static string FormatBytes(long bytes)
    {
        const double gb = 1024.0 * 1024.0 * 1024.0;
        const double mb = 1024.0 * 1024.0;
        if (bytes >= gb) return $"{bytes / gb:0.0} GB";
        if (bytes >= mb) return $"{bytes / mb:0.0} MB";
        return $"{bytes / 1024.0:0.0} KB";
    }

    public event PropertyChangedEventHandler? PropertyChanged;
    private void OnPropertyChanged([CallerMemberName] string? name = null)
        => PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(name));
}
