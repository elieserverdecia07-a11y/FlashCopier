namespace FlashCopier.Models;

public sealed class WindowSettings
{
    public bool IsCompact { get; set; } = false;
    public double NormalWidth { get; set; } = 560;
    public double CompactWidth { get; set; } = 340;
    public double Height { get; set; } = 700;
    public string LastDockSide { get; set; } = "Left";
}
