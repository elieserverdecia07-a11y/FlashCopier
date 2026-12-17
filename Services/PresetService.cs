using System.IO;
using System.Text.Json;
using FlashCopier.Models;

namespace FlashCopier.Services;

public sealed class PresetService
{
    private static readonly string FolderPath = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "FlashCopier");

    private static readonly string FilePath = Path.Combine(FolderPath, "presets.json");

    public List<PresetBatch> LoadAll()
    {
        try
        {
            if (!File.Exists(FilePath)) return new List<PresetBatch>();
            var json = File.ReadAllText(FilePath);
            return JsonSerializer.Deserialize<List<PresetBatch>>(json) ?? new List<PresetBatch>();
        }
        catch { return new List<PresetBatch>(); }
    }

    public void SaveAll(IEnumerable<PresetBatch> presets)
    {
        try
        {
            Directory.CreateDirectory(FolderPath);
            var json = JsonSerializer.Serialize(presets.ToList(), new JsonSerializerOptions { WriteIndented = true });
            File.WriteAllText(FilePath, json);
        }
        catch { }
    }
}
