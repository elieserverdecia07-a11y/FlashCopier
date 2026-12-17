namespace FlashCopier.Models;

public sealed class PresetBatch
{
    public string Name { get; set; } = string.Empty;
    public List<string> Paths { get; set; } = new();
}
