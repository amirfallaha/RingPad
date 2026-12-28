// Saving in the controller: puts the keys and macros of all profiles together, and sends them over USB.
// Only a controller with the RingPad program (version 9 or later) is ever written to; any
// other one takes the question as its normal battery question.
// Format and messages: see the head of firmware/controller/pc_keys.s and firmware/simulator/usb_sim.py.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32.SafeHandles;

namespace RingPad {
    // ---- choices -> the bytes the controller keeps (without the 16 bytes at the front) ----
    static class Pack {
        public const int Room = 0x5000;  // one of the two places in the controller, with its front

        // the app's name of a button -> its bit in the controller; and the same for the
        // buttons a macro can press (order of Names.Buttons)
        static readonly Dictionary<string, int> bit = new Dictionary<string, int> {
            { "A", 13 }, { "B", 12 }, { "X", 4 }, { "Y", 5 }, { "L", 10 }, { "R", 11 }, { "L2", 14 },
            { "R2", 15 }, { "L3", 1 }, { "R3", 2 }, { "SELECT", 3 }, { "START", 0 }, { "Home", 17 },
            { "Up", 9 }, { "Down", 8 }, { "Left", 7 }, { "Right", 6 }, { "AS_P1", 25 }, { "AS_P2", 26 },
            { "AS_P3", 21 }, { "AS_P4", 30 }
        };

        static readonly int[] padBit = { 13, 12, 4, 5, 10, 11, 14, 15, 1, 2, 3, 0, 17, 9, 8, 7, 6 };

        // profiles: name -> button -> what it does. A macro that cannot be read is left
        // out, and its button keeps its original job.
        public static byte[] Body(
            IEnumerable<KeyValuePair<string, Dictionary<string, Assign>>> profiles, Func<string, Macro> load
        ) {
            var tables = new List<byte[]>();
            var macros = new List<byte[]>();
            var number = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
            foreach (var p in profiles.OrderBy(x => x.Key, StringComparer.Ordinal)) {
                var t = new byte[160];
                bool any = false;
                byte[] name = Encoding.BigEndianUnicode.GetBytes(p.Key);
                Array.Copy(name, t, Math.Min(32, name.Length));
                foreach (var k in p.Value) {
                    int b;
                    if (!bit.TryGetValue(k.Key, out b)) continue;
                    var a = k.Value;
                    int kind = 0, mods = 0, code = a.Code;
                    if (a.Kind == "key") {
                        kind = 1;
                        Key(a.Code, a.Mods, out mods, out code);
                    } else if (a.Kind == "media") {
                        kind = 2;
                    } else if (a.Kind == "mouse") {
                        kind = 3;
                        code = 1 << a.Code;
                    } else if (a.Kind == "wheel") {
                        kind = 4;
                    } else if (a.Kind == "macro") {
                        if (!number.TryGetValue(a.Name, out code)) {
                            Macro m = null;
                            try { m = load(a.Name); } catch (IOException) { }
                            if (m == null) continue;
                            code = number[a.Name] = macros.Count;
                            macros.Add(Steps(m));
                        }
                        kind = 5;
                    }
                    if (kind == 0) continue;
                    int at = 32 + 4 * b;
                    t[at] = (byte)kind;
                    t[at + 1] = (byte)mods;
                    t[at + 2] = (byte)code;
                    t[at + 3] = (byte)(code >> 8);
                    any = true;
                }
                if (any)
                    tables.Add(t);
            }
            int list = 20 + 160 * tables.Count, place = list + 4 * macros.Count;
            var o = new List<byte> { (byte)tables.Count, (byte)macros.Count, (byte)list, (byte)(list >> 8) };
            foreach (var t in tables)
                o.AddRange(t);
            foreach (var m in macros) {
                o.Add((byte)place);
                o.Add((byte)(place >> 8));
                o.Add(m[0]);
                o.Add(0);
                place += m.Length - 1;
            }
            foreach (var m in macros)
                o.AddRange(m.Skip(1));
            while (o.Count % 4 != 0)
                o.Add(0);
            return o.ToArray();
        }

        // Ctrl, Shift, Alt, Win are bits for the PC, not keys.
        static void Key(int c, int m, out int mods, out int code) {
            mods = m;
            code = c;
            if (c >= 0xE0 && c <= 0xE7) {
                mods |= 1 << (c - 0xE0);
                code = 0;
            }
        }

        // First byte: how it plays; then the steps. Between two changes there is always at
        // least one report of the PC (8 ms).
        public static byte[] Steps(Macro m) {
            var o = new List<byte> { (byte)(m.Play == "held" ? 1 : m.Play == "toggle" ? 2 : 0) };
            bool first = true;
            Action<int, int> two = (op, v) => {
                o.Add((byte)op);
                o.Add((byte)v);
                o.Add((byte)(v >> 8));
            };
            Action<int> wait = ms => {
                if (ms > 0)
                    two(9, ms);
            };
            foreach (var s in m.Used()) {
                wait(first ? (s.Act == Act.Wait ? m.WaitOf(s) : 0) : Math.Max(Macro.Tick, m.WaitOf(s)));
                first = false;
                if (s.Act == Act.Wait) continue;
                if (s.Act == Act.Move) {
                    foreach (var q in s.Path) {
                        int x = Near(q[0]), y = Near(q[1]);
                        if (x >= -128 && x < 128 && y >= -128 && y < 128) {
                            o.Add(10);
                            o.Add((byte)x);
                            o.Add((byte)y);
                        } else {
                            o.Add(11);
                            o.Add((byte)x);
                            o.Add((byte)(x >> 8));
                            o.Add((byte)y);
                            o.Add((byte)(y >> 8));
                        }
                    }
                    continue;
                }
                if (s.Kind == "wheel") {
                    if (s.Act != Act.Release) {
                        o.Add(6);
                        o.Add((byte)s.Code);
                    }
                    continue;
                }
                int mods, code;
                Key(s.Code, s.Mods, out mods, out code);
                Action<bool> turn = down => {
                    if (s.Kind == "key") {
                        o.Add((byte)(down ? 1 : 2));
                        o.Add((byte)mods);
                        o.Add((byte)code);
                    } else if (s.Kind == "media") {
                        two(3, down ? s.Code : 0);
                    } else if (s.Kind == "mouse") {
                        o.Add((byte)(down ? 4 : 5));
                        o.Add((byte)(1 << s.Code));
                    } else if (s.Kind == "pad" && s.Code >= 0 && s.Code < padBit.Length) {
                        o.Add((byte)(down ? 7 : 8));
                        o.Add((byte)padBit[s.Code]);
                    }
                };
                if (s.Act != Act.Release)
                    turn(true);
                if (s.Act == Act.Press)
                    wait(Math.Max(Macro.Tick, s.Hold));
                if (s.Act != Act.Hold)
                    turn(false);
            }
            // a macro that repeats needs a gap before it starts again
            if (o[0] != 0)
                wait(Macro.Tick);
            o.Add(0);
            return o.ToArray();
        }

        static int Near(int v) { return Math.Max(-32767, Math.Min(32767, v)); }

        public static uint Sum(byte[] body, uint number) {
            uint s = unchecked(number * 33 + (uint)body.Length);
            for (int i = 0; i < body.Length; i += 4)
                s = unchecked(s * 33 + BitConverter.ToUInt32(body, i));
            return s;
        }

        public static byte[] Whole(byte[] body, uint number) {
            var b = new byte[16 + body.Length];
            Encoding.ASCII.GetBytes("K9PC").CopyTo(b, 0);
            BitConverter.GetBytes(body.Length).CopyTo(b, 4);
            BitConverter.GetBytes(Sum(body, number)).CopyTo(b, 8);
            BitConverter.GetBytes(number).CopyTo(b, 12);
            body.CopyTo(b, 16);
            return b;
        }
    }

    // ---- when to save, and what the page says about it ----
    enum State { Nothing, NoController, OldController, Saving, Saved, Other, TooBig, Failed }

    static class Device {
        class Broken : Exception {
            public Broken(string s) : base(s) { }
        }

        // The two doors to the outside. Tests put a simulated controller here; a test never
        // reaches a real one.
        public static Func<string[]> Paths = delegate { return Hid.Paths(); };

        // (message, ms) -> answer or null; message null = close
        public static Func<string, Func<byte[], int, byte[]>> Open = delegate(string p) {
            var h = new Hid(p);
            return h.Ask;
        };

        public static int Quiet = 1200, Pause = 2000;
        public static event Action Changed;
        // How the PC keys reach this PC: 0 cable only (version 9), 1 cable now, 2 through
        // the dongle now, 3 through a dongle that does not pass them on
        public static int Way { get; private set; }
        public static State Now { get; private set; }
        public static int Done { get; private set; }
        public static int Size { get; private set; }

        static readonly object door = new object();
        static byte[] body;
        static bool empty = true, force;
        static long touched;
        static Thread worker;
        static int seen = -1, said;
        static FieldInfo[] busy = new FieldInfo[0];
        static string Mark { get { return Path.Combine(Store.Dir, "saved.txt"); } }

        // On the page's thread, after every layout pass: only does something when a choice was changed.
        public static void Update() {
            if (seen == Store.Version) return;
            bool first = seen < 0;
            seen = Store.Version;
            byte[] b = Pack.Body(
                Store.All(),
                n => Store.Macros().Contains(n, StringComparer.OrdinalIgnoreCase) ? Store.Load(n) : null
            );
            lock (door) {
                if (body == null || !body.SequenceEqual(b))
                    body = b;
                empty = b[0] == 0;
                Size = b.Length + 16;
                Monitor.PulseAll(door);
            }
            if (first) {
                Touch();
                busy = new[] {
                    R.Field("ConfidentialData.S_ReadKey", "isSendData"),
                    R.Field("ConfidentialData.ConfidentialData", "isHidWirteRead")
                }.Where(f => f != null && f.FieldType == typeof(bool)).ToArray();
                worker = new Thread(Work) { IsBackground = true, Name = "RingPad" };
                worker.Start();
            }
        }

        // a click in the app: the app itself may be sending now
        public static void Touch() { Interlocked.Exchange(ref touched, Environment.TickCount64); }

        public static void Force() {
            lock (door) {
                force = true;
                Monitor.PulseAll(door);
            }
        }

        static bool Free() {
            return Environment.TickCount64 - Interlocked.Read(ref touched) >= Quiet
                && !busy.Any(f => (bool)f.GetValue(null));
        }

        static void WaitFree() {
            while (!Free())
                Thread.Sleep(50);
        }

        static void Say(State s, int done = 0) {
            if (Now == s && Done == done && said == Way) return;
            Now = s;
            Done = done;
            said = Way;
            var c = Changed;
            var a = Application.Current;
            if (c != null && a != null)
                a.Dispatcher.BeginInvoke(c);
        }

        static void Work() {
            string known = null;
            byte[] settled = null;
            int failed = 0;
            while (true) {
                try {
                    byte[] b;
                    bool yes;
                    lock (door) {
                        b = body;
                        yes = force;
                    }
                    string[] all = Paths();  // the app itself reads the controller first
                    string now = string.Join("|", all);
                    if (now != known) {
                        known = now;
                        settled = null;
                        failed = 0;
                        if (all.Length > 0)
                            Thread.Sleep(Quiet);
                    }
                    if (all.Length == 0) {
                        Say(empty ? State.Nothing : State.NoController);
                    } else if (settled != b || yes) {
                        WaitFree();
                        bool again = false;
                        lock (door)
                            again = b != body;
                        if (again) continue;
                        State s = Send(all, b, yes);
                        Say(s);
                        if (s != State.Failed) {
                            settled = b;
                            failed = 0;
                            lock (door)
                                force = false;
                        } else if (++failed > 2) {
                            Thread.Sleep(5 * Pause);
                        }
                    }
                } catch (Exception e) {
                    Addon.Log(e);
                    Say(State.Failed);
                    Thread.Sleep(5 * Pause);
                }
                lock (door)
                    Monitor.Wait(door, Pause);
            }
        }

        static byte[] Message(int op, int where, byte[] data, int choice) {
            var q = new byte[64];
            new byte[] { 0x81, 4, 0x21, 1 }.CopyTo(q, 0);
            q[6] = (byte)(op == 0 ? 6 : data.Length);
            q[8] = (byte)op;
            Encoding.ASCII.GetBytes("KEY9").CopyTo(q, 9);
            q[13] = (byte)choice;
            BitConverter.GetBytes(where).CopyTo(q, 14);
            data.CopyTo(q, 18);
            return q;
        }

        // null = no answer of version 9. data: what the answer carries.
        static bool heard;  // the last message was answered, by whatever version

        static byte[] One(
            Func<byte[], int, byte[]> link, int op, int where, byte[] data, int ms, out bool refused
        ) {
            refused = false;
            byte[] q = Message(op, where, data, 0), a = link(q, ms);
            heard = a != null && a.Length >= 24;
            if (!heard) return null;
            for (int i = 9; i < 13; i++)
                if (a[i] != q[i]) return null;
            int n = a[6] | a[7] << 8;
            if (a[8] != op || n > 40 || a.Length < 18 + n || op == 0 && (n < 20 || a[18] < 9 || a[18] > 20))
                return null;
            refused = a[13] != 0;
            return a.Skip(18).Take(n).ToArray();
        }

        static byte[] Do(Func<byte[], int, byte[]> link, int op, int where, byte[] data, int ms) {
            for (int i = 0; i < 4; i++) {
                WaitFree();
                bool no;
                var a = One(link, op, where, data, ms, out no);
                if (a != null && !no && (op != 2 || a.SequenceEqual(data))) return a;
            }
            throw new Broken("step " + op + " at " + where + " does not work");
        }

        static uint[] Front(byte[] a) {  // length, sum, number
            return a.Skip(4).Take(16).All(x => x == 0)
                ? null
                : new[] {
                    BitConverter.ToUInt32(a, 8), BitConverter.ToUInt32(a, 12), BitConverter.ToUInt32(a, 16)
                };
        }

        static string Word(uint[] f) { return string.Join(" ", f); }

        static State Send(string[] all, byte[] b, bool yes) {
            bool old = false, silent = false;
            foreach (string p in all) {
                Func<byte[], int, byte[]> link = null;
                try {
                    link = Open(p);
                    byte[] a = null;
                    bool no;
                    for (int i = 0; i < 4 && a == null && !(i > 1 && heard); i++) {
                        if (i > 0)
                            WaitFree();
                        a = One(link, 0, 0, new byte[0], 500, out no);
                    }
                    // not version 9: nothing more is sent to it
                    if (a == null) {
                        if (heard)
                            old = true;
                        else
                            silent = true;
                        continue;
                    }
                    var f = Front(a);
                    string[] mine = File.Exists(Mark) ? File.ReadAllLines(Mark) : new string[0];
                    bool none = b[0] == 0;
                    if (f != null && f[0] == b.Length && f[1] == Pack.Sum(b, f[2])) {
                        Keep(f);
                        if (none) return State.Nothing;
                        Reach(link, a);
                        return State.Saved;
                    }
                    if (f == null && none) return State.Nothing;
                    // not written from here: ask first
                    if (f != null && !yes && !mine.Contains(Word(f))) return State.Other;
                    if (b.Length + 16 > Pack.Room) return State.TooBig;
                    return Write(link, b, f);
                } catch (Broken e) {
                    Addon.Log(e);
                    return State.Failed;
                } catch (IOException e) {
                    Addon.Log(e);
                    return State.Failed;
                } finally {
                    if (link != null)
                        link(null, 0);
                }
            }
            return old ? State.OldController : silent ? State.Failed : State.NoController;
        }

        // What this PC wrote last, so that nothing from another PC is replaced without asking.
        static void Keep(params uint[][] f) {
            string s = string.Join("\r\n", f.Where(x => x != null).Select(Word)) + "\r\n";
            if (File.Exists(Mark) && File.ReadAllText(Mark) == s) return;
            Directory.CreateDirectory(Store.Dir);
            File.WriteAllText(Mark, s);
        }

        // Into the place that is not in use; the front goes last, so a break at any moment
        // leaves the old choices in use.
        static State Write(Func<byte[], int, byte[]> link, byte[] body, uint[] old) {
            uint number = old == null ? 1 : old[2] + 1;
            byte[] w = Pack.Whole(body, number);
            int pages = (w.Length + 4095) / 4096, parts = (w.Length + 31) / 32;
            Say(State.Saving, 1);
            for (int p = 0; p < pages; p++)
                Do(link, 1, p, new byte[0], 2500);
            for (int i = 1; i <= parts; i++) {
                int at = i == parts ? 0 : 32 * i;
                Do(link, 2, at, w.Skip(at).Take(32).ToArray(), 700);
                Say(State.Saving, Math.Max(1, 99 * i / parts));
            }
            // the answer may get lost: what counts is what is in use afterwards
            Keep(old, new[] { (uint)body.Length, Pack.Sum(body, number), number });
            bool no;
            WaitFree();
            One(link, 4, 0, new byte[0], 1500, out no);
            var f = Front(Do(link, 0, 0, new byte[0], 700));
            if (f == null || f[0] != body.Length || f[2] != number || f[1] != Pack.Sum(body, number))
                throw new Broken("the controller did not take it over");
            Keep(f);
            if (body[0] == 0) return State.Nothing;
            Reach(link, null);
            return State.Saved;
        }

        // Version 10 says how its keys reach the PC. Without a cable it first has to find
        // out what the dongle can do: up to three seconds.
        static void Reach(Func<byte[], int, byte[]> link, byte[] a) {
            bool no;
            for (int i = 0; i < 10; i++) {
                if (a != null && (a.Length < 24 || a[20] != 0)) break;
                if (a != null)
                    Thread.Sleep(300);
                WaitFree();
                a = One(link, 0, 0, new byte[0], 500, out no) ?? a;
            }
            Way = a == null || a.Length < 24 ? 0 : a[20] == 0 ? 3 : a[20];
        }
    }

    // One line that says where the choices are kept now.
    class StateLine : StackPanel {
        readonly TextBlock t = Ui.Text("", 13, Ui.Dim);
        readonly Border go;
        readonly bool brief;
        int turn;

        public StateLine(bool brief) {
            this.brief = brief;
            Orientation = Orientation.Horizontal;
            t.VerticalAlignment = VerticalAlignment.Center;
            Children.Add(t);
            go = Ui.Button("Replace them", 110, Device.Force);
            go.Height = 26;
            go.Margin = new Thickness(12, 0, 0, 0);
            Children.Add(go);
            Action show = delegate { Addon.Try(Show); };
            Loaded += delegate {
                Device.Changed -= show;
                Device.Changed += show;
                Show();
            };
            Unloaded += delegate { Device.Changed -= show; };
            Show();
        }

        void Show() {
            string s = "";
            var c = Ui.Orange;
            int mine = ++turn;
            switch (Device.Now) {
                case State.NoController:
                    s = "Saved on this PC. Connect the controller to save it there";
                    break;
                case State.OldController:
                    s = "Saved on this PC only: this controller cannot keep PC keys yet";
                    break;
                case State.Saving:
                    s = "Saving in the controller…  " + Device.Done + " %";
                    c = Ui.Blue;
                    break;
                case State.Saved:
                    s = Device.Way == 0
                        ? "Saved in the controller. PC keys work over the USB cable"
                        : Device.Way == 3
                        ? "Saved in the controller. This dongle does not pass on PC keys: use the USB cable"
                        : "Saved in the controller. PC keys work" + (
                            Device.Way == 2 ? " without the cable" : ""
                        );
                    c = Device.Way == 3 ? Ui.Orange : Ui.Dim;
                    break;
                case State.Other: s = "The controller holds PC keys that were not saved from here"; break;
                case State.TooBig:
                    s = "Too much for the controller: "
                        + (Device.Size + 1023) / 1024
                        + " KB of 20 KB. Make a macro shorter";
                    break;
                case State.Failed:
                    s = "Saved on this PC, but not in the controller. It is tried again";
                    break;
            }
            t.Text = s;
            t.Foreground = c;
            go.Visibility = Device.Now == State.Other ? Visibility.Visible : Visibility.Collapsed;
            Visibility = s == "" ? Visibility.Collapsed : Visibility.Visible;
            if (brief && Device.Now == State.Saved && Device.Way != 3) {
                var w = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromSeconds(4) };
                w.Tick += delegate {
                    w.Stop();
                    if (turn == mine)
                        Visibility = Visibility.Collapsed;
                };
                w.Start();
            }
        }
    }

    // ---- the controller's own channel for settings. The game's part of it is never opened ----
    sealed class Hid {
        readonly SafeFileHandle h;
        readonly int inLen, outLen;
        readonly ManualResetEvent er = new ManualResetEvent(false), ew = new ManualResetEvent(false);

        public Hid(string path) {
            var c = Look(path);
            if (c == null) throw new IOException("the controller is gone");
            inLen = c.Value.In;
            outLen = c.Value.Out;
            h = CreateFile(path, 0xC0000000, 3, IntPtr.Zero, 3, 0x40000000, IntPtr.Zero);
            if (h.IsInvalid)
                throw new IOException("cannot open the controller, code " + Marshal.GetLastWin32Error());
        }

        // Sends one message and waits for the answer that belongs to it; anything else that
        // arrives is not ours.
        public byte[] Ask(byte[] q, int ms) {
            if (q == null) {
                h.Dispose();
                er.Dispose();
                ew.Dispose();
                return null;
            }
            var o = new byte[outLen];
            Array.Copy(q, o, Math.Min(outLen, q.Length));
            long end = Environment.TickCount64 + ms;
            var a = new byte[inLen];
            using (var read = new Turn(h, er, a)) {
                read.Start(false);
                using (var write = new Turn(h, ew, o)) {
                    write.Start(true);
                    if (write.Wait(ms) < 0) return null;
                }
                while (true) {
                    int n = read.Wait((int)Math.Max(0, end - Environment.TickCount64));
                    if (n < 0) return null;
                    if (n >= 24 && a[0] == 2 && a[1] == 4 && a[4] == q[2] && a[5] == q[3]) {
                        bool mine = true;
                        for (int i = 8; i < 13; i++)
                            mine &= a[i] == q[i];
                        for (int i = 14; i < 18; i++)
                            mine &= a[i] == q[i];
                        if (mine) return (byte[])a.Clone();
                        if (q[8] == 0) return (byte[])a.Clone();
                    }
                    read.Start(false);
                }
            }
        }

        // One reading or writing that Windows does on the side; the memory stays in place
        // until it is really over.
        sealed class Turn : IDisposable {
            readonly SafeFileHandle h;
            readonly ManualResetEvent e;
            readonly byte[] b;
            GCHandle pin;
            readonly IntPtr o;
            bool on;

            public Turn(SafeFileHandle h, ManualResetEvent e, byte[] b) {
                this.h = h;
                this.e = e;
                this.b = b;
                pin = GCHandle.Alloc(b, GCHandleType.Pinned);
                o = Marshal.AllocHGlobal(Marshal.SizeOf(typeof(NativeOverlapped)));
            }

            public void Start(bool write) {
                e.Reset();
                Marshal.StructureToPtr(
                    new NativeOverlapped { EventHandle = e.SafeWaitHandle.DangerousGetHandle() }, o, false
                );
                on = true;
                int n;
                if (
                    !(
                        write
                            ? WriteFile(h, pin.AddrOfPinnedObject(), b.Length, out n, o)
                            : ReadFile(h, pin.AddrOfPinnedObject(), b.Length, out n, o)
                    )
                ) {
                    int w = Marshal.GetLastWin32Error();
                    if (w != 997) {
                        on = false;
                        throw new IOException("the controller is gone, code " + w);
                    }
                }
            }

            public int Wait(int ms) {
                if (!e.WaitOne(ms)) return -1;
                int n;
                bool ok = GetOverlappedResult(h, o, out n, true);
                on = false;
                if (!ok) throw new IOException("the controller is gone, code " + Marshal.GetLastWin32Error());
                return n;
            }

            public void Dispose() {
                if (on) {
                    int n;
                    CancelIoEx(h, o);
                    GetOverlappedResult(h, o, out n, true);
                    on = false;
                }
                Marshal.FreeHGlobal(o);
                pin.Free();
            }
        }

        // 310B: a controller that is there, by cable or through the dongle (an idle dongle
        // has another number).
        public static string[] Paths() {
            var list = new List<string>();
            Guid g;
            HidD_GetHidGuid(out g);
            IntPtr s = SetupDiGetClassDevs(ref g, IntPtr.Zero, IntPtr.Zero, 0x12);
            if (s == new IntPtr(-1)) return new string[0];
            for (int i = 0; ; i++) {
                var d = new Ifd();
                d.Size = Marshal.SizeOf(typeof(Ifd));
                if (!SetupDiEnumDeviceInterfaces(s, IntPtr.Zero, ref g, i, ref d)) break;
                int n;
                SetupDiGetDeviceInterfaceDetail(s, ref d, IntPtr.Zero, 0, out n, IntPtr.Zero);
                if (n <= 0) continue;
                IntPtr b = Marshal.AllocHGlobal(n);
                Marshal.WriteInt32(b, IntPtr.Size == 8 ? 8 : 6);
                if (SetupDiGetDeviceInterfaceDetail(s, ref d, b, n, out n, IntPtr.Zero)) {
                    string p = Marshal.PtrToStringUni(IntPtr.Add(b, 4));
                    if (p.IndexOf("vid_2dc8&pid_310b", StringComparison.OrdinalIgnoreCase) >= 0)
                        list.Add(p);
                }
                Marshal.FreeHGlobal(b);
            }
            SetupDiDestroyDeviceInfoList(s);
            return list.Where(p => Look(p) != null).OrderBy(p => p, StringComparer.Ordinal).ToArray();
        }

        static readonly Dictionary<string, Caps?> looked = new Dictionary<string, Caps?>();

        // Reads the description only (no access rights asked), null when it is not the settings channel.
        static Caps? Look(string p) {
            Caps? r = null;
            if (looked.TryGetValue(p, out r)) return r;
            using (var h = CreateFile(p, 0, 3, IntPtr.Zero, 3, 0, IntPtr.Zero)) {
                if (h.IsInvalid) return null;
                IntPtr pp;
                if (!HidD_GetPreparsedData(h, out pp)) return null;
                Caps c;
                HidP_GetCaps(pp, out c);
                HidD_FreePreparsedData(pp);
                if ((c.Page == 0xFF7A || c.Page == 0xFFA0) && c.In >= 58 && c.Out >= 58)
                    r = c;
            }
            if (looked.Count > 50)
                looked.Clear();
            looked[p] = r;
            return r;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct Ifd {
            public int Size;
            public Guid Class;
            public int Flags;
            public IntPtr Rest;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct Caps {
            public ushort Usage, Page, In, Out, Feature;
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
        static extern int HidP_GetCaps(IntPtr p, out Caps c);
        [DllImport("setupapi.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr SetupDiGetClassDevs(ref Guid g, IntPtr e, IntPtr w, int f);
        [DllImport("setupapi.dll")]
        static extern bool SetupDiEnumDeviceInterfaces(IntPtr s, IntPtr d, ref Guid g, int i, ref Ifd o);

        [DllImport("setupapi.dll", CharSet = CharSet.Unicode)]
        static extern bool SetupDiGetDeviceInterfaceDetail(
            IntPtr s, ref Ifd d, IntPtr b, int size, out int need, IntPtr x
        );

        [DllImport("setupapi.dll")]
        static extern bool SetupDiDestroyDeviceInfoList(IntPtr s);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        static extern SafeFileHandle CreateFile(
            string n, uint access, uint share, IntPtr s, uint how, uint flags, IntPtr t
        );

        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool ReadFile(SafeFileHandle h, IntPtr b, int n, out int got, IntPtr o);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool WriteFile(SafeFileHandle h, IntPtr b, int n, out int got, IntPtr o);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool GetOverlappedResult(SafeFileHandle h, IntPtr o, out int n, bool wait);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool CancelIoEx(SafeFileHandle h, IntPtr o);
    }
}
