using System.IO;
using System.Media;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Threading;

namespace FlashCopier.Services;

public sealed class NotificationService
{
    private readonly byte[] _chimeWavBytes;

    public NotificationService()
    {
        _chimeWavBytes = CreatePleasantChimeWav();
    }

    public void ShowDeviceConnected(string deviceTitle, string deviceSubtitle)
    {
        PlayPleasantTone();

        Application.Current.Dispatcher.Invoke(() =>
        {
            var toast = new Window
            {
                Width = 320,
                Height = 76,
                WindowStyle = WindowStyle.None,
                AllowsTransparency = true,
                Background = Brushes.Transparent,
                Topmost = true,
                ShowInTaskbar = false,
                ResizeMode = ResizeMode.NoResize
            };

            var workArea = SystemParameters.WorkArea;
            toast.Left = workArea.Right - toast.Width - 16;
            toast.Top = workArea.Bottom - toast.Height - 16;

            var card = new Border
            {
                Background = new SolidColorBrush(Color.FromRgb(28, 32, 40)),
                BorderBrush = new SolidColorBrush(Color.FromRgb(64, 192, 87)),
                BorderThickness = new Thickness(1),
                CornerRadius = new CornerRadius(8),
                Padding = new Thickness(12, 8, 12, 8)
            };

            var grid = new Grid();
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(36) });
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

            var badge = new Border
            {
                Width = 28,
                Height = 28,
                CornerRadius = new CornerRadius(14),
                Background = new SolidColorBrush(Color.FromRgb(43, 138, 62)),
                VerticalAlignment = VerticalAlignment.Center
            };
            badge.Child = new TextBlock
            {
                Text = "USB",
                Foreground = Brushes.White,
                FontSize = 9,
                FontWeight = FontWeights.Bold,
                HorizontalAlignment = HorizontalAlignment.Center,
                VerticalAlignment = VerticalAlignment.Center
            };

            var textStack = new StackPanel
            {
                VerticalAlignment = VerticalAlignment.Center,
                Margin = new Thickness(8, 0, 0, 0)
            };

            textStack.Children.Add(new TextBlock
            {
                Text = "Dispositivo Conectado",
                Foreground = Brushes.White,
                FontSize = 13,
                FontWeight = FontWeights.SemiBold
            });

            textStack.Children.Add(new TextBlock
            {
                Text = $"{deviceTitle} — {deviceSubtitle}",
                Foreground = new SolidColorBrush(Color.FromRgb(173, 181, 189)),
                FontSize = 11,
                TextTrimming = TextTrimming.CharacterEllipsis
            });

            Grid.SetColumn(badge, 0);
            Grid.SetColumn(textStack, 1);
            grid.Children.Add(badge);
            grid.Children.Add(textStack);
            card.Child = grid;
            toast.Content = card;

            toast.Show();

            var timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(3.5) };
            timer.Tick += (_, _) =>
            {
                timer.Stop();
                toast.Close();
            };
            timer.Start();
        });
    }

    private void PlayPleasantTone()
    {
        try
        {
            using var stream = new MemoryStream(_chimeWavBytes);
            using var player = new SoundPlayer(stream);
            player.Play();
        }
        catch
        {
            SystemSounds.Asterisk.Play();
        }
    }

    private static byte[] CreatePleasantChimeWav()
    {
        const int sampleRate = 44100;
        const int channels = 1;
        const int bitsPerSample = 16;
        const double durationSeconds = 0.36;
        int totalSamples = (int)(sampleRate * durationSeconds);

        short[] pcm = new short[totalSamples];
        for (int i = 0; i < totalSamples; i++)
        {
            double t = (double)i / sampleRate;
            double freq = t < 0.16 ? 523.25 : 783.99;
            double localT = t < 0.16 ? t : (t - 0.16);
            double envelope = Math.Exp(-localT * 14.0) * Math.Min(1.0, localT * 120.0);
            double sample = Math.Sin(2.0 * Math.PI * freq * t) * envelope * 0.25;
            pcm[i] = (short)(sample * short.MaxValue);
        }

        int dataLength = pcm.Length * sizeof(short);
        using var ms = new MemoryStream();
        using var bw = new BinaryWriter(ms);

        bw.Write("RIFF"u8);
        bw.Write(36 + dataLength);
        bw.Write("WAVE"u8);
        bw.Write("fmt "u8);
        bw.Write(16);
        bw.Write((short)1);
        bw.Write((short)channels);
        bw.Write(sampleRate);
        bw.Write(sampleRate * channels * bitsPerSample / 8);
        bw.Write((short)(channels * bitsPerSample / 8));
        bw.Write((short)bitsPerSample);
        bw.Write("data"u8);
        bw.Write(dataLength);

        foreach (short s in pcm)
            bw.Write(s);

        return ms.ToArray();
    }
}
