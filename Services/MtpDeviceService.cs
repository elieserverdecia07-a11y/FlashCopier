using System.IO;
using System.Reflection;
using FlashCopier.Models;

namespace FlashCopier.Services;

public sealed class MtpDeviceService
{
    private const int SsfDrives = 0x11;

    public List<ConnectedDevice> ScanMtpDevices()
    {
        var devices = new List<ConnectedDevice>();

        try
        {
            var shellType = Type.GetTypeFromProgID("Shell.Application");
            if (shellType is null) return devices;

            object? shell = Activator.CreateInstance(shellType);
            if (shell is null) return devices;

            object? drivesFolder = shellType.InvokeMember(
                "NameSpace", BindingFlags.InvokeMethod, null, shell, new object[] { SsfDrives });
            if (drivesFolder is null) return devices;

            object? items = drivesFolder.GetType().InvokeMember(
                "Items", BindingFlags.InvokeMethod, null, drivesFolder, null);
            if (items is null) return devices;

            int count = Convert.ToInt32(items.GetType().InvokeMember(
                "Count", BindingFlags.GetProperty, null, items, null));

            for (int i = 0; i < count; i++)
            {
                object? item = items.GetType().InvokeMember(
                    "Item", BindingFlags.InvokeMethod, null, items, new object[] { i });
                if (item is null) continue;

                bool isFileSystem = Convert.ToBoolean(item.GetType().InvokeMember(
                    "IsFileSystem", BindingFlags.GetProperty, null, item, null));
                bool isFolder = Convert.ToBoolean(item.GetType().InvokeMember(
                    "IsFolder", BindingFlags.GetProperty, null, item, null));

                string name = Convert.ToString(item.GetType().InvokeMember(
                    "Name", BindingFlags.GetProperty, null, item, null)) ?? "Teléfono MTP";
                string path = Convert.ToString(item.GetType().InvokeMember(
                    "Path", BindingFlags.GetProperty, null, item, null)) ?? name;

                if (!isFileSystem && isFolder && LooksLikePortableDevice(name, path))
                {
                    object? targetFolder = ResolvePrimaryStorageFolder(item) ?? item;
                    devices.Add(new ConnectedDevice(
                        $"MTP::{path}", path, name, DriveType.Unknown, 0, 0,
                        isFileSystem: false, isMobileMtp: true, shellFolder: targetFolder));
                }
            }
        }
        catch { }

        return devices;
    }

    public bool CopyFilesToMtpDevice(
        ConnectedDevice device,
        IReadOnlyList<TransferFileItem> files,
        Action<int, double, string> onProgress)
    {
        if (!device.IsMobileMtp || device.ShellFolder is null || files.Count == 0)
            return false;

        try
        {
            var byFolder = files.GroupBy(f =>
            {
                string? dir = Path.GetDirectoryName(f.RelativePath);
                return string.IsNullOrWhiteSpace(dir) ? string.Empty : dir;
            });

            long totalBytes = Math.Max(1, files.Sum(f => f.SizeBytes));
            long copiedBytes = 0;
            var sw = System.Diagnostics.Stopwatch.StartNew();

            foreach (var group in byFolder)
            {
                device.Cancellation?.Token.ThrowIfCancellationRequested();
                device.PauseGate.Wait(device.Cancellation?.Token ?? CancellationToken.None);

                object destFolder = EnsureMtpSubfolder(device.ShellFolder, group.Key);

                foreach (var file in group)
                {
                    device.Cancellation?.Token.ThrowIfCancellationRequested();
                    device.PauseGate.Wait(device.Cancellation?.Token ?? CancellationToken.None);

                    if (!File.Exists(file.SourcePath)) continue;

                    destFolder.GetType().InvokeMember(
                        "CopyHere", BindingFlags.InvokeMethod, null, destFolder, new object[] { file.SourcePath, 20 });

                    copiedBytes += file.SizeBytes;
                    int percent = (int)Math.Clamp((copiedBytes * 100.0) / totalBytes, 0, 100);
                    double elapsed = Math.Max(0.1, sw.Elapsed.TotalSeconds);
                    double mbps = (copiedBytes / (1024.0 * 1024.0)) / elapsed;

                    onProgress(percent, mbps, sw.Elapsed.ToString(@"hh\:mm\:ss"));
                }
            }

            sw.Stop();
            onProgress(100, 0.0, sw.Elapsed.ToString(@"hh\:mm\:ss"));
            return true;
        }
        catch (OperationCanceledException) { throw; }
        catch { return false; }
    }

    private static object? ResolvePrimaryStorageFolder(object deviceItem)
    {
        try
        {
            object? subFolder = deviceItem.GetType().InvokeMember("GetFolder", BindingFlags.InvokeMethod, null, deviceItem, null);
            if (subFolder is null) return null;

            object? children = subFolder.GetType().InvokeMember("Items", BindingFlags.InvokeMethod, null, subFolder, null);
            if (children is null) return subFolder;

            int count = Convert.ToInt32(children.GetType().InvokeMember("Count", BindingFlags.GetProperty, null, children, null));
            return count > 0
                ? children.GetType().InvokeMember("Item", BindingFlags.InvokeMethod, null, children, new object[] { 0 })
                : subFolder;
        }
        catch { return null; }
    }

    private static object EnsureMtpSubfolder(object rootStorageItemOrFolder, string relativeFolder)
    {
        object currentFolder = GetAsFolder(rootStorageItemOrFolder) ?? rootStorageItemOrFolder;
        if (string.IsNullOrWhiteSpace(relativeFolder)) return currentFolder;

        foreach (string part in relativeFolder.Split(new[] { '\\', '/' }, StringSplitOptions.RemoveEmptyEntries))
        {
            object? existing = FindSubItemByName(currentFolder, part);
            if (existing is not null)
            {
                currentFolder = GetAsFolder(existing) ?? existing;
            }
            else
            {
                currentFolder.GetType().InvokeMember("NewFolder", BindingFlags.InvokeMethod, null, currentFolder, new object[] { part });
                object? created = FindSubItemByName(currentFolder, part);
                if (created is not null) currentFolder = GetAsFolder(created) ?? created;
            }
        }
        return currentFolder;
    }

    private static object? FindSubItemByName(object folderObj, string name)
    {
        object? folder = GetAsFolder(folderObj);
        if (folder is null) return null;

        object? items = folder.GetType().InvokeMember("Items", BindingFlags.InvokeMethod, null, folder, null);
        if (items is null) return null;

        int count = Convert.ToInt32(items.GetType().InvokeMember("Count", BindingFlags.GetProperty, null, items, null));
        for (int i = 0; i < count; i++)
        {
            object? item = items.GetType().InvokeMember("Item", BindingFlags.InvokeMethod, null, items, new object[] { i });
            if (item is null) continue;
            string itemName = Convert.ToString(item.GetType().InvokeMember("Name", BindingFlags.GetProperty, null, item, null)) ?? string.Empty;
            if (string.Equals(itemName, name, StringComparison.OrdinalIgnoreCase)) return item;
        }
        return null;
    }

    private static object? GetAsFolder(object itemOrFolder)
    {
        var type = itemOrFolder.GetType();
        var prop = type.GetProperty("GetFolder");
        if (prop is not null) return prop.GetValue(itemOrFolder);
        try { return type.InvokeMember("GetFolder", BindingFlags.InvokeMethod, null, itemOrFolder, null); }
        catch { return itemOrFolder; }
    }

    private static bool LooksLikePortableDevice(string name, string path)
    {
        string ln = name.ToLowerInvariant();
        string lp = path.ToLowerInvariant();
        if (ln.Contains("panel de control") || ln.Contains("control panel") ||
            ln.Contains("papelera") || ln.Contains("recycle") || ln.Contains("red") || ln.Contains("network"))
            return false;

        return lp.Contains("::{") || ln.Contains("galaxy") || ln.Contains("redmi") ||
               ln.Contains("xiaomi") || ln.Contains("iphone") || ln.Contains("motorola") ||
               ln.Contains("samsung") || ln.Contains("huawei") || ln.Contains("realme") ||
               ln.Contains("phone") || ln.Contains("móvil") || ln.Contains("movil") ||
               lp.StartsWith("\\\\?\\usb", StringComparison.OrdinalIgnoreCase);
    }
}
