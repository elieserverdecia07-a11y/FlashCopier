using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Interop;

namespace FlashCopier.Services;

public sealed class TrayIconService : IDisposable
{
    private const int WM_APP_TRAYICON = 0x8001;
    private const int WM_LBUTTONUP = 0x0202;
    private const int WM_RBUTTONUP = 0x0205;
    private const uint NIF_MESSAGE = 0x0001;
    private const uint NIF_ICON = 0x0002;
    private const uint NIF_TIP = 0x0004;
    private const uint NIM_ADD = 0x00000000;
    private const uint NIM_MODIFY = 0x00000001;
    private const uint NIM_DELETE = 0x00000002;

    private readonly Window _mainWindow;
    private readonly Action _onExitRequested;
    private HwndSource? _messageSource;
    private IntPtr _iconHandle = IntPtr.Zero;
    private bool _ownsIconHandle;
    private bool _isAdded;
    private bool _disposed;

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct NOTIFYICONDATA
    {
        public int cbSize;
        public IntPtr hWnd;
        public uint uID;
        public uint uFlags;
        public uint uCallbackMessage;
        public IntPtr hIcon;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
        public string szTip;
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern bool Shell_NotifyIcon(uint dwMessage, ref NOTIFYICONDATA lpData);
    [DllImport("user32.dll")]
    private static extern bool DestroyIcon(IntPtr hIcon);
    [DllImport("user32.dll")]
    private static extern bool GetCursorPos(out POINT lpPoint);
    [StructLayout(LayoutKind.Sequential)]
    private struct POINT { public int X; public int Y; }

    public TrayIconService(Window mainWindow, Action onExitRequested)
    {
        _mainWindow = mainWindow;
        _onExitRequested = onExitRequested;
    }

    public void Initialize(string tooltip = "FlashCopier")
    {
        if (_isAdded) return;
        var p = new HwndSourceParameters("FlashCopierTrayMsgWindow") { Width = 1, Height = 1, WindowStyle = unchecked((int)0x80000000) };
        _messageSource = new HwndSource(p);
        _messageSource.AddHook(WndProc);
        (_iconHandle, _ownsIconHandle) = CreateTrayIconHandle();
        var data = new NOTIFYICONDATA
        {
            cbSize = Marshal.SizeOf<NOTIFYICONDATA>(), hWnd = _messageSource.Handle, uID = 1,
            uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP, uCallbackMessage = WM_APP_TRAYICON,
            hIcon = _iconHandle, szTip = tooltip.Length > 127 ? tooltip[..127] : tooltip
        };
        _isAdded = Shell_NotifyIcon(NIM_ADD, ref data);
    }

    public void UpdateTooltip(string tooltip)
    {
        if (!_isAdded || _messageSource is null) return;
        var data = new NOTIFYICONDATA
        {
            cbSize = Marshal.SizeOf<NOTIFYICONDATA>(), hWnd = _messageSource.Handle, uID = 1,
            uFlags = NIF_TIP, szTip = tooltip.Length > 127 ? tooltip[..127] : tooltip
        };
        Shell_NotifyIcon(NIM_MODIFY, ref data);
    }

    public void ToggleMainWindowVisibility()
    {
        Application.Current.Dispatcher.Invoke(() =>
        {
            if (!_mainWindow.IsVisible || _mainWindow.WindowState == WindowState.Minimized) ShowMainWindow();
            else HideMainWindow();
        });
    }

    public void ShowMainWindow()
    {
        Application.Current.Dispatcher.Invoke(() =>
        {
            _mainWindow.ShowInTaskbar = true;
            if (!_mainWindow.IsVisible) _mainWindow.Show();
            if (_mainWindow.WindowState == WindowState.Minimized) _mainWindow.WindowState = WindowState.Normal;
            _mainWindow.Activate();
            _mainWindow.Topmost = true;
            _mainWindow.Topmost = false;
        });
    }

    public void HideMainWindow() => Application.Current.Dispatcher.Invoke(() => _mainWindow.Hide());

    private IntPtr WndProc(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (msg == WM_APP_TRAYICON)
        {
            int mouseMsg = unchecked((int)(lParam.ToInt64() & 0xFFFF));
            if (mouseMsg == WM_LBUTTONUP) { ToggleMainWindowVisibility(); handled = true; }
            else if (mouseMsg == WM_RBUTTONUP) { ShowContextMenu(); handled = true; }
        }
        return IntPtr.Zero;
    }

    private void ShowContextMenu()
    {
        Application.Current.Dispatcher.Invoke(() =>
        {
            GetCursorPos(out _);
            var menu = new ContextMenu();
            var toggleItem = new MenuItem
            {
                Header = _mainWindow.IsVisible && _mainWindow.WindowState != WindowState.Minimized
                    ? "Ocultar ventana" : "Abrir ventana"
            };
            toggleItem.Click += (_, _) => ToggleMainWindowVisibility();
            var exitItem = new MenuItem { Header = "Salir de FlashCopier" };
            exitItem.Click += (_, _) => _onExitRequested();
            menu.Items.Add(toggleItem);
            menu.Items.Add(new Separator());
            menu.Items.Add(exitItem);
            menu.Placement = System.Windows.Controls.Primitives.PlacementMode.MousePoint;
            menu.IsOpen = true;
        });
    }

    private static (IntPtr Handle, bool OwnsHandle) CreateTrayIconHandle()
    {
        try
        {
            string icoPath = Path.Combine(AppContext.BaseDirectory, "Assets", "app-icon.ico");
            if (File.Exists(icoPath))
            {
                using var icon = new Icon(icoPath, 32, 32);
                using var bmp = icon.ToBitmap();
                return (bmp.GetHicon(), true);
            }
            string pngPath = Path.Combine(AppContext.BaseDirectory, "Assets", "app-icon.png");
            if (File.Exists(pngPath))
            {
                using var bmp = new Bitmap(pngPath);
                using var resized = new Bitmap(bmp, new System.Drawing.Size(32, 32));
                return (resized.GetHicon(), true);
            }
        }
        catch { }
        return (SystemIcons.Application.Handle, false);
    }

    public void Dispose()
    {
        if (_disposed) return;
        _disposed = true;
        if (_isAdded && _messageSource is not null)
        {
            var data = new NOTIFYICONDATA { cbSize = Marshal.SizeOf<NOTIFYICONDATA>(), hWnd = _messageSource.Handle, uID = 1 };
            Shell_NotifyIcon(NIM_DELETE, ref data);
            _isAdded = false;
        }
        if (_ownsIconHandle && _iconHandle != IntPtr.Zero) { DestroyIcon(_iconHandle); _iconHandle = IntPtr.Zero; }
        if (_messageSource is not null) { _messageSource.RemoveHook(WndProc); _messageSource.Dispose(); _messageSource = null; }
    }
}
