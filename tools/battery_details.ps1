# Shows more than the tray program: percentage, voltage, the settings, and how far the recording of the
# battery curve is. Works by cable and through the dongle.
# It sends one read-only query (81 04 21 01 00 00 06) and changes nothing on the controller.
# Protocol notes: https://github.com/MiguelSanzBr/8bitdo-ultimate2-linux/blob/main/docs/PROTOCOL.md
param([int]$TimeoutMs = 1500, [string]$Word = "BAT?")

Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;

public class PadResult {
    public string Product, Status, Firmware = "", Hex = "";
    public int Battery = -1;
}

public static class PadBattery {
    public static string Word = "";

    [StructLayout(LayoutKind.Sequential)]
    struct IFD {
        public int cb;
        public Guid g;
        public int f;
        public IntPtr r;
    }

    [StructLayout(LayoutKind.Sequential)]
    struct ATTR {
        public int Size;
        public ushort VID, PID, Ver;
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
    static extern bool HidD_GetAttributes(SafeFileHandle h, ref ATTR a);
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

    static List<string> Paths() {
        var list = new List<string>();
        Guid g;
        HidD_GetHidGuid(out g);
        IntPtr s = SetupDiGetClassDevs(ref g, IntPtr.Zero, IntPtr.Zero, 0x12);
        for (int i = 0; ; i++) {
            var d = new IFD();
            d.cb = Marshal.SizeOf(typeof(IFD));
            if (!SetupDiEnumDeviceInterfaces(s, IntPtr.Zero, ref g, i, ref d)) break;
            int n;
            SetupDiGetDeviceInterfaceDetail(s, ref d, IntPtr.Zero, 0, out n, IntPtr.Zero);
            IntPtr b = Marshal.AllocHGlobal(n);
            Marshal.WriteInt32(b, IntPtr.Size == 8 ? 8 : 6);
            if (SetupDiGetDeviceInterfaceDetail(s, ref d, b, n, out n, IntPtr.Zero)) {
                string p = Marshal.PtrToStringUni(IntPtr.Add(b, 4));
                if (p.ToLowerInvariant().Contains("vid_2dc8"))
                    list.Add(p);
            }
            Marshal.FreeHGlobal(b);
        }
        SetupDiDestroyDeviceInfoList(s);
        return list;
    }

    public static List<PadResult> Query(int timeoutMs) {
        var results = new List<PadResult>();
        foreach (string p in Paths()) {
            var a = new ATTR();
            a.Size = Marshal.SizeOf(typeof(ATTR));
            var c = new CAPS();
            // Access 0: look at the interface's description without opening it for input.
            using (var h = CreateFile(p, 0, 3, IntPtr.Zero, 3, 0, IntPtr.Zero)) {
                if (h.IsInvalid) continue;
                HidD_GetAttributes(h, ref a);
                IntPtr pp;
                if (!HidD_GetPreparsedData(h, out pp)) continue;
                HidP_GetCaps(pp, out c);
                HidD_FreePreparsedData(pp);
            }
            // Only the vendor config interfaces; the gamepad interface is never opened.
            if (c.UsagePage != 0xFF7A && c.UsagePage != 0xFFA0) continue;
            if ((a.PID != 0x310B && a.PID != 0x6013) || c.In < 24 || c.Out < 8) continue;
            var r = new PadResult();
            r.Product = String.Format("{0:X4}:{1:X4}", a.VID, a.PID);
            results.Add(r);
            try {
                Ask(p, c.In, c.Out, timeoutMs, r);
            } catch (Exception e) {
                r.Status = "error: " + e.GetBaseException().Message;
            }
        }
        return results;
    }

    static void Ask(string path, int inLen, int outLen, int timeoutMs, PadResult r) {
        var h = CreateFile(path, 0xC0000000, 3, IntPtr.Zero, 3, 0x40000000, IntPtr.Zero);
        if (h.IsInvalid) {
            r.Status = "cannot open (error " + Marshal.GetLastWin32Error() + ")";
            return;
        }
        using (var fs = new FileStream(h, FileAccess.ReadWrite, 1, true)) {
            var req = new byte[outLen];
            new byte[] { 0x81, 0x04, 0x21, 0x01, 0x00, 0x00, 0x06 }.CopyTo(req, 0);
            System.Text.Encoding.ASCII.GetBytes(Word).CopyTo(req, 9);
            var buf = new byte[inLen];
            var read = fs.ReadAsync(buf, 0, inLen);
            if (!fs.WriteAsync(req, 0, outLen).Wait(timeoutMs)) {
                r.Status = "write timeout";
                return;
            }
            var sw = Stopwatch.StartNew();
            while (true) {
                int left = timeoutMs - (int)sw.ElapsedMilliseconds;
                if (left <= 0 || !read.Wait(left)) {
                    r.Status = "no answer";
                    return;
                }
                int n = read.Result;
                r.Hex = BitConverter.ToString(buf, 0, Math.Min(n, 64));
                if (n >= 24 && buf[0] == 0x02 && buf[1] == 0x04 && buf[4] == 0x21 && buf[5] == 0x01) {
                    int fw = buf[19] | (buf[20] << 8);
                    r.Firmware = (fw / 100) + "." + (fw % 100).ToString("00");
                    if (buf[18] >= 1 && buf[18] <= 100) {
                        r.Battery = buf[18];
                        r.Status = "ok";
                    } else {
                        r.Status = "answered without a battery level";
                    }
                    return;
                }
                buf = new byte[inLen];
                read = fs.ReadAsync(buf, 0, inLen);
            }
        }
    }
}
'@

[PadBattery]::Word = $Word

$recording = @(
    'normal: the own curve is in use, or there is nothing to do'
    'waits for a full charge'
    'recording while you play until the battery is empty'
    'waits for a charge from empty'
    'the battery was empty, waits for the charge'
    'recording the charge'
)

foreach ($pad in [PadBattery]::Query($TimeoutMs)) {
    "$($pad.Product) $($pad.Status)$(if ($pad.Battery -ge 0) { ", battery $($pad.Battery) %" })"
    if (-not $pad.Hex) { continue }
    "raw answer: $($pad.Hex)"

    $bytes = $pad.Hex -split '-' | ForEach-Object { [Convert]::ToInt32($_, 16) }
    if ($bytes.Count -lt 53 -or $bytes[25] -ne 0xB8) {
        'This controller has no RingPad (version 8 or later).'
        continue
    }

    # The block R in firmware/controller/symbols.py begins at byte 29.
    $state = $bytes[29..52]
    $voltage = ($state[0] + 256 * $state[1] + 65536 * $state[2] + 16777216 * $state[3]) / 32
    "voltage:    $([int]$voltage) mV, shown as $($bytes[28]) %"
    "reminder:   $($bytes[26]) %"
    "red light:  $($bytes[27] -band 1), with the lights off: $($bytes[27] -shr 1 -band 1)"
    "recording:  $($recording[$state[14]])"
    "            $($state[8] + 256 * $state[9]) values, own curve: $($state[21]), charger finished: $($state[19])"
}
