using System.Diagnostics;
using System.IO;
using System.Windows;
using FlashCopier.Models;

namespace FlashCopier.Services;

public sealed record TransferFileItem(string SourcePath, string RelativePath, long SizeBytes);

public sealed class TransferEngineService
{
    private const int BufferSizeBytes = 1024 * 1024;
    private readonly MtpDeviceService _mtpDeviceService = new();

    public List<TransferFileItem> CollectFiles(IEnumerable<string> selectedPaths)
    {
        var result = new List<TransferFileItem>();
        foreach (var rawPath in selectedPaths)
        {
            if (string.IsNullOrWhiteSpace(rawPath)) continue;
            if (File.Exists(rawPath))
            {
                var info = new FileInfo(rawPath);
                result.Add(new TransferFileItem(info.FullName, info.Name, info.Length));
            }
            else if (Directory.Exists(rawPath))
            {
                var rootDir = new DirectoryInfo(rawPath);
                string baseName = rootDir.Name;
                foreach (var file in rootDir.EnumerateFiles("*", SearchOption.AllDirectories))
                {
                    string rel = Path.GetRelativePath(rootDir.FullName, file.FullName);
                    result.Add(new TransferFileItem(file.FullName, Path.Combine(baseName, rel), file.Length));
                }
            }
        }
        return result;
    }

    public async Task CopyToDeviceAsync(
        ConnectedDevice device,
        IReadOnlyList<TransferFileItem> files,
        string destinationSubfolderName = "FlashCopier")
    {
        long totalBytes = files.Sum(f => f.SizeBytes);
        if (totalBytes == 0)
        {
            UpdateUi(device, d => { d.ProgressPercent = 100; d.SpeedMBps = 0; d.ElapsedTime = "00:00:00"; d.StatusText = "Completado"; });
            return;
        }
        if (device.IsMobileMtp)
        {
            await CopyMtpInternalAsync(device, files);
            return;
        }
        if (device.FreeBytes < totalBytes)
        {
            UpdateUi(device, d => { d.SpeedMBps = 0; d.StatusText = "Sin espacio suficiente"; });
            return;
        }
        await CopyFileSystemInternalAsync(device, files, totalBytes, destinationSubfolderName);
    }

    private async Task CopyFileSystemInternalAsync(
        ConnectedDevice device,
        IReadOnlyList<TransferFileItem> files,
        long totalBytes,
        string destinationSubfolderName)
    {
        device.Cancellation = new CancellationTokenSource();
        device.PauseGate.Set();
        var token = device.Cancellation.Token;
        string targetRoot = Path.Combine(device.RootPath, destinationSubfolderName);
        Directory.CreateDirectory(targetRoot);

        long copiedBytes = 0;
        byte[] buffer = new byte[BufferSizeBytes];
        var sw = Stopwatch.StartNew();
        long lastBytes = 0;
        double lastSec = 0;

        UpdateUi(device, d => { d.ProgressPercent = 0; d.SpeedMBps = 0; d.ElapsedTime = "00:00:00"; d.StatusText = "Copiando"; });

        try
        {
            foreach (var item in files)
            {
                token.ThrowIfCancellationRequested();
                device.PauseGate.Wait(token);

                string destPath = Path.Combine(targetRoot, item.RelativePath);
                string? destDir = Path.GetDirectoryName(destPath);
                if (!string.IsNullOrEmpty(destDir)) Directory.CreateDirectory(destDir);

                using var src = new FileStream(item.SourcePath, FileMode.Open, FileAccess.Read, FileShare.Read, BufferSizeBytes, true);
                using var dst = new FileStream(destPath, FileMode.Create, FileAccess.Write, FileShare.None, BufferSizeBytes, true);

                int read;
                while ((read = await src.ReadAsync(buffer.AsMemory(0, buffer.Length), token)) > 0)
                {
                    token.ThrowIfCancellationRequested();
                    device.PauseGate.Wait(token);
                    await dst.WriteAsync(buffer.AsMemory(0, read), token);
                    copiedBytes += read;

                    double sec = sw.Elapsed.TotalSeconds;
                    double dSec = sec - lastSec;
                    if (dSec >= 0.25 || copiedBytes == totalBytes)
                    {
                        double mbps = dSec > 0 ? ((copiedBytes - lastBytes) / (1024.0 * 1024.0)) / dSec : 0.0;
                        int pct = (int)Math.Clamp((copiedBytes * 100.0) / totalBytes, 0, 100);
                        string timeStr = sw.Elapsed.ToString(@"hh\:mm\:ss");
                        lastBytes = copiedBytes;
                        lastSec = sec;
                        UpdateUi(device, d => { d.ProgressPercent = pct; d.SpeedMBps = mbps; d.ElapsedTime = timeStr; });
                    }
                }
            }

            sw.Stop();
            long freeNow = TryGetFreeSpace(device.RootPath, device.FreeBytes);
            string finalTime = sw.Elapsed.ToString(@"hh\:mm\:ss");
            UpdateUi(device, d => { d.FreeBytes = freeNow; d.ProgressPercent = 100; d.SpeedMBps = 0; d.ElapsedTime = finalTime; d.StatusText = "Completado"; });
        }
        catch (OperationCanceledException)
        {
            sw.Stop();
            string cTime = sw.Elapsed.ToString(@"hh\:mm\:ss");
            UpdateUi(device, d => { d.SpeedMBps = 0; d.ElapsedTime = cTime; d.StatusText = "Cancelado"; });
        }
        catch (Exception ex)
        {
            sw.Stop();
            string eTime = sw.Elapsed.ToString(@"hh\:mm\:ss");
            UpdateUi(device, d => { d.SpeedMBps = 0; d.ElapsedTime = eTime; d.StatusText = $"Error: {ex.Message}"; });
        }
        finally
        {
            device.PauseGate.Set();
            device.Cancellation?.Dispose();
            device.Cancellation = null;
        }
    }

    private async Task CopyMtpInternalAsync(ConnectedDevice device, IReadOnlyList<TransferFileItem> files)
    {
        device.Cancellation = new CancellationTokenSource();
        device.PauseGate.Set();
        UpdateUi(device, d => d.StatusText = "Copiando (MTP)");
        try
        {
            bool ok = await Task.Run(() => _mtpDeviceService.CopyFilesToMtpDevice(
                device, files, (pct, mbps, elapsed) =>
                    UpdateUi(device, d => { d.ProgressPercent = pct; d.SpeedMBps = mbps; d.ElapsedTime = elapsed; })));
            UpdateUi(device, d => { d.SpeedMBps = 0; d.StatusText = ok ? "Completado" : "Error MTP"; if (ok) d.ProgressPercent = 100; });
        }
        catch (OperationCanceledException)
        {
            UpdateUi(device, d => { d.SpeedMBps = 0; d.StatusText = "Cancelado"; });
        }
        finally
        {
            device.PauseGate.Set();
            device.Cancellation?.Dispose();
            device.Cancellation = null;
        }
    }

    public void Cancel(ConnectedDevice device) { device.PauseGate.Set(); device.Cancellation?.Cancel(); }
    public bool HasActiveTransfers(IEnumerable<ConnectedDevice> devices) => devices.Any(d => d.Cancellation is not null);
    public bool AnyPaused(IEnumerable<ConnectedDevice> devices) => devices.Any(d => d.Cancellation is not null && !d.PauseGate.IsSet);

    public void TogglePauseAll(IEnumerable<ConnectedDevice> devices)
    {
        var active = devices.Where(d => d.Cancellation is not null).ToList();
        if (active.Count == 0) return;
        bool resume = active.Any(d => !d.PauseGate.IsSet);
        foreach (var dev in active)
        {
            if (resume) { dev.PauseGate.Set(); UpdateUi(dev, d => d.StatusText = "Copiando"); }
            else { dev.PauseGate.Reset(); UpdateUi(dev, d => { d.SpeedMBps = 0; d.StatusText = "Pausado"; }); }
        }
    }

    public void CancelAll(IEnumerable<ConnectedDevice> devices)
    {
        foreach (var dev in devices.Where(d => d.Cancellation is not null)) Cancel(dev);
    }

    private static long TryGetFreeSpace(string rootPath, long fallback)
    {
        try { var di = new DriveInfo(rootPath); return di.IsReady ? di.AvailableFreeSpace : fallback; }
        catch { return fallback; }
    }

    private static void UpdateUi(ConnectedDevice device, Action<ConnectedDevice> action)
    {
        var app = Application.Current;
        if (app is null) { action(device); return; }
        if (app.Dispatcher.CheckAccess()) action(device);
        else app.Dispatcher.Invoke(() => action(device));
    }
}
