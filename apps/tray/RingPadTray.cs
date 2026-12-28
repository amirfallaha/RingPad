// Shows the battery level of an 8BitDo Ultimate 2 Wireless controller as a number in the tray.
// The number appears when the controller connects (2.4G dongle, USB cable or Bluetooth)
// and disappears when it leaves.
// Reading only: one query over USB (81 04 21 01 00 00 06), or the standard Battery Level
// value over Bluetooth.
// Protocol notes: https://github.com/MiguelSanzBr/8bitdo-ultimate2-linux/blob/main/docs/PROTOCOL.md
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;
using Microsoft.Win32.SafeHandles;
using Windows.Devices.Bluetooth;
using Windows.Devices.Bluetooth.GenericAttributeProfile;
using Windows.Devices.Enumeration;
using Windows.Foundation;
using Windows.Storage.Streams;
[assembly: System.Reflection.AssemblyTitle("RingPad Tray")]
[assembly: System.Reflection.AssemblyProduct("RingPad")]
[assembly: System.Reflection.AssemblyVersion("12.0.0.0")]
[assembly: System.Reflection.AssemblyFileVersion("12.0.0.0")]

public enum PadState { Disconnected, NoAnswer, Ok }

public class PadReading {
    public PadState State = PadState.Disconnected;
    public int Percent = -1;
    public string Link = "";

    public static PadReading Of(int percent, string link) {
        return new PadReading {
            State = percent > 0 ? PadState.Ok : PadState.NoAnswer, Percent = percent, Link = link
        };
    }
}

public static class Pad {
    public static PadReading Read() {
        PadReading usb = UsbPad.Read();
        if (usb.State == PadState.Ok) return usb;
        PadReading bt = BluetoothPad.Read();
        return bt.State == PadState.Disconnected ? usb : bt;
    }
}

public static class UsbPad {
    [StructLayout(LayoutKind.Sequential)]
    struct IFD {
        public int cb;
        public Guid g;
        public int f;
        public IntPtr r;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct CAPS {
        public ushort Usage, UsagePage, In, Out, Feat;
        [MarshalAs(UnmanagedType.ByValArray, SizeConst = 27)]
        public ushort[] Rest;
    }

    [DllImport("hid.dll")]
    static extern void HidD_GetHidGuid(out Guid g);
    [DllImport("hid.dll")]
    static extern bool HidD_GetPreparsedData(SafeFileHandle h, out IntPtr p);
    [DllImport("hid.dll")]
    static extern bool HidD_FreePreparsedData(IntPtr p);
    [DllImport("hid.dll")]
    static extern int HidP_GetCaps(IntPtr p, out CAPS c);
    [DllImport("setupapi.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr SetupDiGetClassDevs(ref Guid g, IntPtr e, IntPtr w, int f);
    [DllImport("setupapi.dll")]
    static extern bool SetupDiEnumDeviceInterfaces(IntPtr s, IntPtr d, ref Guid g, int i, ref IFD o);

    [DllImport("setupapi.dll", CharSet = CharSet.Unicode)]
    static extern bool SetupDiGetDeviceInterfaceDetail(
        IntPtr s, ref IFD d, IntPtr b, int sz, out int need, IntPtr x
    );

    [DllImport("setupapi.dll")]
    static extern bool SetupDiDestroyDeviceInfoList(IntPtr s);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern SafeFileHandle CreateFile(string n, uint a, uint sh, IntPtr s, uint c, uint f, IntPtr t);

    static List<string> HidPaths() {
        var list = new List<string>();
        Guid g;
        HidD_GetHidGuid(out g);
        IntPtr s = SetupDiGetClassDevs(ref g, IntPtr.Zero, IntPtr.Zero, 0x12);  // present device interfaces
        for (int i = 0; ; i++) {
            var d = new IFD();
            d.cb = Marshal.SizeOf(typeof(IFD));
            if (!SetupDiEnumDeviceInterfaces(s, IntPtr.Zero, ref g, i, ref d)) break;
            int n;
            SetupDiGetDeviceInterfaceDetail(s, ref d, IntPtr.Zero, 0, out n, IntPtr.Zero);
            IntPtr b = Marshal.AllocHGlobal(n);
            Marshal.WriteInt32(b, IntPtr.Size == 8 ? 8 : 6);
            if (SetupDiGetDeviceInterfaceDetail(s, ref d, b, n, out n, IntPtr.Zero))
                list.Add(Marshal.PtrToStringUni(IntPtr.Add(b, 4)).ToLowerInvariant());
            Marshal.FreeHGlobal(b);
        }
        SetupDiDestroyDeviceInfoList(s);
        return list;
    }

    public static PadReading Read() {
        List<string> all = HidPaths();
        // Only the vendor config interface. The gamepad interface that games use is never opened.
        List<string> pads = all.FindAll(p => p.Contains("vid_2dc8&pid_310b&mi_02"));
        // The dongle is 6013 while no controller uses it, and turns into 310B once one connects.
        // So a controller that is present while the dongle sits idle must be on the cable.
        string link = all.Exists(p => p.Contains("vid_2dc8&pid_6013")) ? "USB cable" : "USB";
        var result = new PadReading();
        foreach (string p in pads) {
            int percent = -1;
            try { percent = Ask(p, 1000); } catch (Exception) { }  // unplugged mid-read: same as no answer
            result = PadReading.Of(percent, link);
            if (result.State == PadState.Ok) break;
        }
        return result;
    }

    static int Ask(string path, int timeoutMs) {
        var h = CreateFile(path, 0xC0000000, 3, IntPtr.Zero, 3, 0x40000000, IntPtr.Zero);
        if (h.IsInvalid) return -1;
        using (var fs = new FileStream(h, FileAccess.ReadWrite, 1, true)) {
            IntPtr pp;
            CAPS c;
            if (!HidD_GetPreparsedData(h, out pp)) return -1;
            HidP_GetCaps(pp, out c);
            HidD_FreePreparsedData(pp);
            if (c.UsagePage != 0xFF7A || c.In < 24 || c.Out < 8) return -1;

            var req = new byte[c.Out];
            new byte[] { 0x81, 0x04, 0x21, 0x01, 0x00, 0x00, 0x06 }.CopyTo(req, 0);
            var buf = new byte[c.In];
            var read = fs.ReadAsync(buf, 0, buf.Length);
            if (!fs.WriteAsync(req, 0, req.Length).Wait(timeoutMs)) return -1;
            var sw = Stopwatch.StartNew();
            while (true) {
                int left = timeoutMs - (int)sw.ElapsedMilliseconds;
                if (left <= 0 || !read.Wait(left)) return -1;
                if (read.Result >= 24
                    && buf[0] == 0x02
                    && buf[1] == 0x04
                    && buf[4] == 0x21
                    && buf[5] == 0x01)
                    return buf[18] <= 100 ? buf[18] : -1;
                buf = new byte[c.In];
                read = fs.ReadAsync(buf, 0, buf.Length);
            }
        }
    }
}

public static class BluetoothPad {
    static readonly Guid BatteryLevel = new Guid("00002a19-0000-1000-8000-00805f9b34fb");
    static readonly Guid BatteryService = new Guid("0000180f-0000-1000-8000-00805f9b34fb");

    public static string ConnectedSelector() {
        return BluetoothLEDevice.GetDeviceSelectorFromConnectionStatus(BluetoothConnectionStatus.Connected);
    }

    static T Wait<T>(IAsyncOperation<T> op) {
        var sw = Stopwatch.StartNew();
        while (op.Status == AsyncStatus.Started) {
            if (sw.ElapsedMilliseconds > 4000) {
                op.Cancel();
                throw new TimeoutException();
            }
            Thread.Sleep(5);
        }
        return op.GetResults();  // throws if the operation failed
    }

    public static PadReading Read() {
        var result = new PadReading();
        try {
            foreach (DeviceInformation info in Wait(DeviceInformation.FindAllAsync(ConnectedSelector()))) {
                if (info.Name.IndexOf("8BitDo", StringComparison.OrdinalIgnoreCase) < 0) continue;
                int percent = -1;
                try { percent = Ask(info.Id); } catch (Exception) { }  // dropped mid-read: same as no answer
                result = PadReading.Of(percent, "Bluetooth");
                if (result.State == PadState.Ok) break;
            }
        } catch (Exception) { }  // Bluetooth is off or missing
        return result;
    }

    // Asks the controller itself. The level that Windows Settings shows is a stored copy
    // that can be out of date.
    static int Ask(string id) {
        using (BluetoothLEDevice device = Wait(BluetoothLEDevice.FromIdAsync(id))) {
            if (device == null || device.ConnectionStatus != BluetoothConnectionStatus.Connected) return -1;
            GattDeviceServicesResult services = Wait(device.GetGattServicesForUuidAsync(BatteryService));
            if (services.Status != GattCommunicationStatus.Success) return -1;
            int percent = -1;
            foreach (GattDeviceService service in services.Services)
                using (service) {
                    if (percent > 0) continue;
                    GattCharacteristicsResult found = Wait(
                        service.GetCharacteristicsForUuidAsync(BatteryLevel)
                    );
                    if (found.Status != GattCommunicationStatus.Success || found.Characteristics.Count == 0)
                        continue;
                    GattReadResult value = Wait(
                        found.Characteristics[0].ReadValueAsync(BluetoothCacheMode.Uncached)
                    );
                    if (value.Status != GattCommunicationStatus.Success || value.Value.Length < 1) continue;
                    byte level = DataReader.FromBuffer(value.Value).ReadByte();
                    if (level <= 100)
                        percent = level;
                }
            return percent;
        }
    }
}

public static class TrayArt {
    public static Bitmap Draw(int percent, bool lightTaskbar, int size) {
        var bmp = new Bitmap(size, size, PixelFormat.Format32bppArgb);
        Color normal = lightTaskbar ? Color.FromArgb(26, 26, 26) : Color.White;
        Color low = lightTaskbar ? Color.FromArgb(196, 43, 28) : Color.FromArgb(255, 110, 100);
        using (var g = Graphics.FromImage(bmp))
            using (var path = new GraphicsPath())
                using (var family = new FontFamily("Segoe UI"))
                    using (var brush = new SolidBrush(percent <= 20 ? low : normal)) {
                        g.SmoothingMode = SmoothingMode.AntiAlias;
                        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                        path.AddString(
                            percent.ToString(), family, (int)FontStyle.Bold, 100f, PointF.Empty,
                            StringFormat.GenericTypographic
                        );
                        RectangleF r = path.GetBounds();
                        float sx = size / r.Width;
                        float sy = Math.Min(size * 0.82f / r.Height, sx * 1.5f);
                        sx = Math.Min(sx, sy);
                        using (var m = new Matrix()) {
                            m.Translate(size / 2f, size / 2f);
                            m.Scale(sx, sy);
                            m.Translate(-(r.X + r.Width / 2f), -(r.Y + r.Height / 2f));
                            path.Transform(m);
                        }
                        g.FillPath(brush, path);
                    }
        return bmp;
    }
}

// Windows sends WM_DEVICECHANGE to every top-level window when a device is plugged in or removed.
public class DeviceChangeWindow : NativeWindow {
    readonly Action changed;

    public DeviceChangeWindow(Action onChange) {
        changed = onChange;
        CreateHandle(new CreateParams { Caption = "RingPadTray" });
    }

    protected override void WndProc(ref Message m) {
        if (m.Msg == 0x0219)
            changed();
        base.WndProc(ref m);
    }
}

public class TrayApp : ApplicationContext {
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string RunName = "RingPadTray";
    const int SettleMs = 500, IdleMs = 30000, MaxMisses = 4;
    [DllImport("user32.dll")]
    static extern bool DestroyIcon(IntPtr h);
    [DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();

    readonly NotifyIcon tray = new NotifyIcon();
    readonly System.Windows.Forms.Timer timer = new System.Windows.Forms.Timer();
    readonly ToolStripMenuItem status = new ToolStripMenuItem("...") { Enabled = false };
    readonly ToolStripMenuItem startup = new ToolStripMenuItem("Start with Windows");
    readonly SynchronizationContext ui = SynchronizationContext.Current;
    readonly DeviceChangeWindow usbEvents;
    DeviceWatcher bluetoothEvents;
    IntPtr iconHandle = IntPtr.Zero;
    bool busy;
    int misses;
    DateTime settleUntil;

    TrayApp() {
        var menu = new ContextMenuStrip();
        menu.Items.Add(status);
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Refresh now", null, delegate { Refresh(); });
        startup.Click += delegate { ToggleStartup(); };
        menu.Items.Add(startup);
        menu.Items.Add("Exit", null, delegate { Quit(); });
        menu.Opening += delegate { startup.Checked = StartsWithWindows(); };
        tray.ContextMenuStrip = menu;

        timer.Tick += delegate { Refresh(); };
        usbEvents = new DeviceChangeWindow(Nudge);
        WatchBluetooth();
        Nudge();
    }

    void WatchBluetooth() {
        try {
            bluetoothEvents = DeviceInformation.CreateWatcher(BluetoothPad.ConnectedSelector());
            bluetoothEvents.Added += (w, d) => ui.Post(delegate { Nudge(); }, null);
            bluetoothEvents.Removed += (w, d) => ui.Post(delegate { Nudge(); }, null);
            bluetoothEvents.Updated += (w, d) => { };  // must be handled for Added and Removed to keep coming
            bluetoothEvents.Start();
        } catch (Exception) {
            // no Bluetooth: the regular check still runs
            bluetoothEvents = null;
        }
    }

    // Something was connected or removed: look now, and keep looking for a few seconds while it settles.
    void Nudge() {
        settleUntil = DateTime.UtcNow.AddSeconds(5);
        misses = 0;
        Refresh();
    }

    void Refresh() {
        if (busy) return;
        busy = true;
        timer.Stop();
        Task.Factory.StartNew<PadReading>(
            Pad.Read, CancellationToken.None, TaskCreationOptions.None, TaskScheduler.Default
        ).ContinueWith(
            t => {
                busy = false;
                Apply(t.IsFaulted ? new PadReading() : t.Result);
            },
            TaskScheduler.FromCurrentSynchronizationContext()
        );
    }

    void Apply(PadReading r) {
        bool retry = false;
        if (r.State == PadState.Ok) {
            misses = 0;
            Show(r);
        } else if (r.State == PadState.Disconnected) {
            misses = 0;
            Hide();
        } else if (++misses >= MaxMisses) {
            // connected but silent for several tries
            Hide();
        } else {
            retry = true;
        }
        timer.Interval = retry || DateTime.UtcNow < settleUntil ? SettleMs : IdleMs;
        timer.Start();
    }

    void Show(PadReading r) {
        IntPtr old = iconHandle;
        using (var bmp = TrayArt.Draw(r.Percent, LightTaskbar(), SystemInformation.SmallIconSize.Width))
            iconHandle = bmp.GetHicon();
        tray.Icon = Icon.FromHandle(iconHandle);
        tray.Text = status.Text = "Controller battery: " + r.Percent + "% (" + r.Link + ")";
        tray.Visible = true;
        if (old != IntPtr.Zero)
            DestroyIcon(old);
    }

    void Hide() { tray.Visible = false; }

    static bool LightTaskbar() {
        using (
            var k = Registry.CurrentUser.OpenSubKey(
                @"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            )
        )
            return k != null && Convert.ToInt32(k.GetValue("SystemUsesLightTheme", 0)) == 1;
    }

    static string StartCommand() { return "\"" + Application.ExecutablePath + "\""; }

    static bool StartsWithWindows() {
        using (var k = Registry.CurrentUser.OpenSubKey(RunKey))
            return k != null
                && String.Equals(
                    k.GetValue(RunName) as string, StartCommand(), StringComparison.OrdinalIgnoreCase
                );
    }

    static void ToggleStartup() {
        bool on = StartsWithWindows();
        using (var k = Registry.CurrentUser.CreateSubKey(RunKey)) {
            if (on)
                k.DeleteValue(RunName, false);
            else
                k.SetValue(RunName, StartCommand());
        }
    }

    void Quit() {
        timer.Stop();
        if (bluetoothEvents != null)
            try { bluetoothEvents.Stop(); } catch (Exception) { }
        usbEvents.DestroyHandle();
        tray.Visible = false;
        tray.Dispose();
        ExitThread();
    }

    [STAThread]
    static void Main() {
        bool first;
        using (var mutex = new Mutex(true, "RingPadTray", out first)) {
            if (!first) return;  // already running
            SetProcessDPIAware();
            Application.EnableVisualStyles();
            using (var context = new WindowsFormsSynchronizationContext()) {
                SynchronizationContext.SetSynchronizationContext(context);
                Application.Run(new TrayApp());
            }
        }
    }
}
