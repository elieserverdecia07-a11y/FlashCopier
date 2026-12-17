using System.IO;
using System.Text.Json;
using FlashCopier.Models;

namespace FlashCopier.Services;

public sealed class SettingsService
{
    private static readonly string FolderPath = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "FlashCopier");

    private static readonly string FilePath = Path.Combine(FolderPath, "settings.json");

    public WindowSettings Load()
    {
        try
        {
            if (!File.Exists(FilePath))
                return new WindowSettings();

            var json = File.ReadAllText(FilePath);
            return JsonSerializer.Deserialize<WindowSettings>(json) ?? new WindowSettings();
        }
        catch
        {
            return new WindowSettings();
        }
    }

    public void Save(WindowSettings settings)
    {
        try
        {
            Directory.CreateDirectory(FolderPath);
            var json = JsonSerializer.Serialize(settings, new JsonSerializerOptions
            {
                WriteIndented = true
            });
            File.WriteAllText(FilePath, json);
        }
        catch
        {
        }
    }
}
