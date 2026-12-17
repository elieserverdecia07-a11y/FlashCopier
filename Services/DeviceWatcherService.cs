using System.IO;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;
using FlashCopier.Models;

namespace FlashCopier.Services;

public sealed class DeviceWatcherService
{
    private const int WM_DEVICECHANGE = 0x0219;
    private const int DBT_DEVICEARRIVAL = 0x8000;
    private const int DBT_DEVICEREMOVECOMPLETE = 0x8004;

    private readonly MtpDeviceService _mtpDeviceService = new();

    public event Action<ConnectedDevice>? DeviceConnected;
    public event Action<string>? DeviceDisconnected;
    public event Action? DevicesUpdated;

    private HwndSource? _hwndSource;
    private readonly HashSet<string> _knownDeviceIds = new(StringComparer.OrdinalIgnoreCase);

    public void AttachToWindow(Window window)
    {
        var helper = new WindowInteropHelper(window);
        if (helper.Handle != IntPtr.Zero)
        {
            _hwndSource = HwndSource.FromHwnd(helper.Handle);
            _hwndSource?.AddHook(WndProc);
        }
        else
        {
            window.SourceInitialized += (_, _) =>
            {
                var h = new WindowInteropHelper(window).Handle;
                _hwndSource = HwndSource.FromHwnd(h);
                _hwndSource?.AddHook(WndProc);
            };
        }
    }

    public List<ConnectedDevice> ScanCurrentDevices(bool notifyNewArrivals)
    {
        var currentList = new List<ConnectedDevice>();
        var currentIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        foreach (var drive in DriveInfo.GetDrives())
        {
            if (!drive.IsReady) continue;

            try
            {
                string root = drive.RootDirectory.FullName;
                string deviceId = $"DRIVE::{root}";
                string label = string.IsNullOrWhiteSpace(drive.VolumeLabel)
                    ? (drive.DriveType == DriveType.Fixed && root.StartsWith("C", StringComparison.OrdinalIgnoreCase)
                        ? "Disco local"
                        : "Sin etiqueta")
                    : drive.VolumeLabel;

                var model = new ConnectedDevice(deviceId, root, label, drive.DriveType,
                    drive.TotalSize, drive.AvailableFreeSpace, isFileSystem: true, isMobileMtp: false);

                currentList.Add(model);
                currentIds.Add(deviceId);
                if (notifyNewArrivals && !_knownDeviceIds.Contains(deviceId))
                    DeviceConnected?.Invoke(model);
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }

        foreach (var mtpDevice in _mtpDeviceService.ScanMtpDevices())
        {
            if (currentIds.Contains(mtpDevice.DeviceId)) continue;
            currentList.Add(mtpDevice);
            currentIds.Add(mtpDevice.DeviceId);
            if (notifyNewArrivals && !_knownDeviceIds.Contains(mtpDevice.DeviceId))
                DeviceConnected?.Invoke(mtpDevice);
        }

        foreach (var oldId in _knownDeviceIds.ToList())
        {
            if (!currentIds.Contains(oldId))
                DeviceDisconnected?.Invoke(oldId);
        }

        _knownDeviceIds.Clear();
        foreach (var id in currentIds) _knownDeviceIds.Add(id);

        DevicesUpdated?.Invoke();
        return currentList;
    }

    private IntPtr WndProc(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (msg == WM_DEVICECHANGE)
        {
            int eventCode = unchecked((int)(wParam.ToInt64() & 0xFFFF));
            if (eventCode == DBT_DEVICEARRIVAL || eventCode == DBT_DEVICEREMOVECOMPLETE)
            {
                Application.Current.Dispatcher.BeginInvoke(new Action(() =>
                    ScanCurrentDevices(notifyNewArrivals: true)));
            }
        }
        return IntPtr.Zero;
    }

    public void Detach()
    {
        if (_hwndSource != null)
        {
            _hwndSource.RemoveHook(WndProc);
            _hwndSource = null;
        }
    }
}
