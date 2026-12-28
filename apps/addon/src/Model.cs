// What a button does, what a macro is made of, and where both are kept (plain text files in our own folder).
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;

namespace RingPad {
    class Assign {
        public string Kind, Name = "";  // Kind: key, media, mouse, wheel, macro
        public int Code, Mods;

        public override string ToString() {
            return Kind == "macro" ? Name : Names.Mods(Mods) + Names.Of(Kind, Code);
        }

        public string Line() { return Kind == "macro" ? "macro " + Name : Kind + " " + Code + " " + Mods; }

        public static Assign Parse(string s) {
            int i = s.IndexOf(' ');
            if (i < 0) return null;
            string k = s.Substring(0, i), v = s.Substring(i + 1);
            if (k == "macro") return new Assign { Kind = k, Name = v };
            var p = v.Split(' ');
            int c, m;
            if (p.Length != 2
                || !int.TryParse(p[0], out c)
                || !int.TryParse(p[1], out m)
                || !Names.Known(k))
                return null;
            return new Assign { Kind = k, Code = c, Mods = m };
        }
    }

    enum Act { Press, Hold, Release, Wait, Move }

    class Step {
        public int Wait;
        public Act Act;
        public string Kind = "key";
        public int Code, Mods, Hold = 30;
        public List<int[]> Path;  // one {dx, dy} for every 8 ms

        public int Length {
            get {
                return Act == Act.Press && Kind != "wheel"
                    ? Hold
                    : Act == Act.Move && Path != null
                    ? Path.Count * Macro.Tick
                    : 0;
            }
        }

        public string Text() {
            if (Act == Act.Wait) return "Wait";
            if (Act == Act.Move)
                return "Move mouse  "
                    + Arrow(Path.Sum(p => p[0]), "→", "←")
                    + "  "
                    + Arrow(Path.Sum(p => p[1]), "↓", "↑");
            return (Kind == "pad" ? "Controller " : "") + Names.Mods(Mods) + Names.Of(Kind, Code);
        }

        static string Arrow(int v, string plus, string minus) { return (v < 0 ? minus : plus) + Math.Abs(v); }

        public Step Copy() {
            var s = (Step)MemberwiseClone();
            if (Path != null)
                s.Path = Path.Select(p => new[] { p[0], p[1] }).ToList();
            return s;
        }

        // A straight movement of dx, dy in ms, rounded so that the sum is exact.
        public static Step Line(int dx, int dy, int ms) {
            int n = Math.Max(1, ms / Macro.Tick);
            var l = new List<int[]>();
            int x = 0, y = 0;
            for (int i = 1; i <= n; i++) {
                int nx = (int)Math.Round(dx * (double)i / n), ny = (int)Math.Round(dy * (double)i / n);
                l.Add(new[] { nx - x, ny - y });
                x = nx;
                y = ny;
            }
            return new Step { Act = Act.Move, Kind = "move", Path = l };
        }
    }

    class Macro {
        public const int Tick = 8;  // the controller's keyboard and mouse report every 8 ms
        public string Name = "", Play = "once", Delay = "recorded";
        public int Fixed = 50;
        public bool Move = true;
        public List<Step> Steps = new List<Step>();

        public int WaitOf(Step s) {
            return s.Act == Act.Wait ? s.Wait : Delay == "none" ? 0 : Delay == "fixed" ? Fixed : s.Wait;
        }

        public IEnumerable<Step> Used() { return Steps.Where(s => Move || s.Act != Act.Move); }

        public int Total() {
            int t = 0;
            bool first = true;
            foreach (var s in Used()) {
                t += Math.Max(first ? 0 : Tick, first && s.Act != Act.Wait ? 0 : WaitOf(s)) + s.Length;
                first = false;
            }
            return t;
        }

        public Macro Copy() {
            var m = (Macro)MemberwiseClone();
            m.Steps = Steps.Select(s => s.Copy()).ToList();
            return m;
        }

        public string Save() {
            var b = new StringBuilder("macro 1\r\n");
            b.Append(
                "play " + Play + "\r\ndelay " + Delay + "\r\nfixed " + Fixed + "\r\nmove "
                    + (Move ? "on" : "off") + "\r\n"
            );
            foreach (var s in Steps)
                b.Append(
                    "step "
                        + s.Wait
                        + " "
                        + s.Act.ToString().ToLowerInvariant()
                        + " "
                        + s.Kind
                        + " "
                        + s.Code
                        + " "
                        + s.Mods
                        + " "
                        + s.Hold
                        + (
                            s.Path == null
                                ? ""
                                : " " + string.Join(";", s.Path.Select(p => p[0] + "," + p[1]))
                        )
                        + "\r\n"
                );
            return b.ToString();
        }

        public static Macro Parse(string name, string text) {
            var m = new Macro { Name = name };
            foreach (string line in text.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries)) {
                var p = line.Split(' ');
                int v;
                if (p.Length < 2) continue;
                if (p[0] == "play" && (p[1] == "once" || p[1] == "held" || p[1] == "toggle"))
                    m.Play = p[1];
                if (p[0] == "delay" && (p[1] == "recorded" || p[1] == "none" || p[1] == "fixed"))
                    m.Delay = p[1];
                if (p[0] == "fixed" && int.TryParse(p[1], out v))
                    m.Fixed = Clamp(v);
                if (p[0] == "move")
                    m.Move = p[1] == "on";
                if (p[0] != "step" || p.Length < 7) continue;
                Act a;
                int w, c, d, h;
                if (!Enum.TryParse(p[2], true, out a)
                    || !int.TryParse(p[1], out w)
                    || !int.TryParse(p[4], out c)
                    || !int.TryParse(p[5], out d)
                    || !int.TryParse(p[6], out h))
                    continue;
                var s = new Step {
                    Wait = Clamp(w), Act = a, Kind = p[3], Code = c, Mods = d, Hold = Clamp(h)
                };
                if (a == Act.Move) {
                    if (p.Length < 8) continue;
                    s.Path = p[7].Split(';').Select(q => q.Split(',')).Select(q => new[] {
                        int.Parse(q[0]), int.Parse(q[1])
                    }).ToList();
                } else if (a != Act.Wait && !Names.Known(s.Kind)) {
                    continue;
                }
                m.Steps.Add(s);
            }
            return m;
        }

        public static int Clamp(int v) { return Math.Max(0, Math.Min(60000, v)); }
    }

    static class Store {
        public static string Dir, Profile = "";
        public static int Version;
        public static Action Changed;

        static void Say() {
            Version++;
            if (Changed != null)
                Changed();
        }

        // profile -> button -> what it does
        static readonly Dictionary<string, Dictionary<string, Assign>> maps =
            new Dictionary<string, Dictionary<string, Assign>>();
        static List<string> macros;

        static string Safe(string n) {
            return string.Join("_", n.Split(Path.GetInvalidFileNameChars())).Trim().TrimEnd('.');
        }

        // Whose file it is: the name in its first line, otherwise the name of the file itself.
        static string Owner(string f) {
            string l = File.ReadLines(f).FirstOrDefault();
            return l != null && l.StartsWith("# ") ? l.Substring(2) : Path.GetFileNameWithoutExtension(f);
        }

        // The file of a profile. Windows takes "First" and "FIRST" for one file, and "a:"
        // and "a?" would both be "a_": then the second one gets a number, so that no
        // profile reads or overwrites the keys of another.
        static string MapFile(string p) {
            string d = Path.Combine(Dir, "profiles");
            if (Directory.Exists(d))
                foreach (string f in Directory.GetFiles(d, "*.txt"))
                    if (Owner(f) == p) return f;
            for (int i = 1; ; i++) {
                string f = Path.Combine(d, Safe(p) + (i == 1 ? "" : " (" + i + ")") + ".txt");
                if (!File.Exists(f)) return f;
            }
        }

        static string MacroFile(string n) { return Path.Combine(Dir, "macros", Safe(n) + ".txt"); }

        static void Write(string file, string text) {
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            File.WriteAllText(file + ".new", text, new UTF8Encoding(false));
            File.Move(file + ".new", file, true);
        }

        static Dictionary<string, Assign> Map(string p) {
            Dictionary<string, Assign> d;
            if (maps.TryGetValue(p, out d)) return d;
            maps[p] = d = new Dictionary<string, Assign>();
            string f = MapFile(p);
            if (p == "" || !File.Exists(f)) return d;
            foreach (string l in File.ReadAllLines(f)) {
                if (l.StartsWith("# ")) continue;
                int i = l.IndexOf('=');
                var a = i < 0 ? null : Assign.Parse(l.Substring(i + 1));
                if (a != null)
                    d[l.Substring(0, i)] = a;
            }
            return d;
        }

        static void WriteMap(string p) {
            if (p == "") return;
            string f = MapFile(p);
            Write(
                f,
                (Path.GetFileNameWithoutExtension(f) == p ? "" : "# " + p + "\r\n")
                    + string.Concat(Map(p).Select(k => k.Key + "=" + k.Value.Line() + "\r\n"))
            );
        }

        public static Assign Get(string button) {
            Assign a;
            return Map(Profile).TryGetValue(button, out a) ? a : null;
        }

        public static void Set(string button, Assign a) {
            var d = Map(Profile);
            if (a == null) {
                if (!d.Remove(button)) return;
            } else {
                d[button] = a;
            }
            WriteMap(Profile);
            Say();
        }

        public static List<string> Macros() {
            if (macros == null) {
                string d = Path.Combine(Dir, "macros");
                macros = Directory.Exists(d)
                    ? Directory.GetFiles(d, "*.txt").Select(Path.GetFileNameWithoutExtension).OrderBy(
                        x => x, StringComparer.OrdinalIgnoreCase
                    ).ToList()
                    : new List<string>();
            }
            return macros;
        }

        public static Macro Load(string n) { return Macro.Parse(n, File.ReadAllText(MacroFile(n))); }

        public static string Free(string n) {
            for (int i = 2; ; i++)
                if (!Macros().Contains(n + " " + i, StringComparer.OrdinalIgnoreCase)) return n + " " + i;
        }

        // "" when the name can be used, otherwise what is wrong with it.
        public static string Wrong(string n, string old) {
            n = n.Trim();
            return n == ""
                ? "Give the macro a name"
                : Safe(n) != n || n.Length > 32
                ? "This name cannot be used"
                : !string.Equals(
                    n, old, StringComparison.OrdinalIgnoreCase
                ) && Macros().Contains(n, StringComparer.OrdinalIgnoreCase)
                ? "A macro with this name exists"
                : "";
        }

        public static void Save(Macro m, string old) {
            Write(MacroFile(m.Name), m.Save());
            if (old != null && old != m.Name) {
                if (!string.Equals(old, m.Name, StringComparison.OrdinalIgnoreCase))
                    File.Delete(MacroFile(old));
                Each(
                    a => a.Kind == "macro" && a.Name == old, a => new Assign { Kind = "macro", Name = m.Name }
                );
            }
            macros = null;
            Say();
        }

        public static void Delete(string n) {
            File.Delete(MacroFile(n));
            Each(a => a.Kind == "macro" && a.Name == n, a => null);
            macros = null;
            Say();
        }

        // All PC macros, with their places on the buttons of every profile. The app's own
        // macros are other files and stay.
        public static void DeleteAll() {
            var done = new HashSet<string>();
            try {
                foreach (string n in Macros().ToList()) {
                    File.Delete(MacroFile(n));
                    done.Add(n);
                }
            } finally {
                macros = null;
                Each(a => a.Kind == "macro" && done.Contains(a.Name), a => null);
                Say();
            }
        }

        // Every profile with its real name: a name with signs that a file cannot have is
        // kept in the first line of the file.
        public static Dictionary<string, Dictionary<string, Assign>> All() {
            string d = Path.Combine(Dir, "profiles");
            if (Directory.Exists(d))
                foreach (string f in Directory.GetFiles(d, "*.txt"))
                    Map(Owner(f));
            return maps;
        }

        // The app gave a profile another name (keep: the old name is still in use, so both have
        // the keys). Without keys under the old name nothing is touched.
        public static void Rename(string old, string now, bool keep) {
            if (old == now || now == "" || Map(old).Count == 0) return;
            // the new file is there before the old one goes
            maps[now] = new Dictionary<string, Assign>(Map(old));
            string was = MapFile(old);
            WriteMap(now);
            if (!keep) {
                maps.Remove(old);
                File.Delete(was);
            }
            Say();
        }

        // Renaming or deleting a macro reaches the buttons of every profile.
        static void Each(Func<Assign, bool> which, Func<Assign, Assign> to) {
            foreach (string p in All().Keys.ToList()) {
                var m = maps[p];
                var hit = m.Where(k => which(k.Value)).Select(k => k.Key).ToList();
                foreach (string b in hit) {
                    var a = to(m[b]);
                    if (a == null)
                        m.Remove(b);
                    else
                        m[b] = a;
                }
                if (hit.Count > 0)
                    WriteMap(p);
            }
        }
    }

    // Names of the keys. The codes are the standard USB ones the controller itself will send.
    static class Names {
        public static readonly Dictionary<int, string> Keys = new Dictionary<int, string>();

        public static readonly string[] MouseButtons = { "Left click", "Right click", "Middle click" },
            Wheel = { "Wheel up", "Wheel down", "Wheel left", "Wheel right" };

        public static readonly KeyValuePair<int, string>[] Media = {
            P(0xB6, "Previous"), P(0xCD, "Play / Pause"), P(0xB5, "Next"), P(0xE2, "Mute"),
            P(0xEA, "Volume −"), P(0xE9, "Volume +")
        };

        public static readonly string[] Buttons = {
            "A", "B", "X", "Y", "LB", "RB", "LT", "RT", "L3", "R3", "View", "Menu", "Home", "↑", "↓", "←", "→"
        };

        static KeyValuePair<int, string> P(int k, string v) { return new KeyValuePair<int, string>(k, v); }

        static readonly string[] ModNames = {
            "Ctrl", "Shift", "Alt", "Win", "Right Ctrl", "Right Shift", "Right Alt", "Right Win"
        };

        static Names() {
            for (int i = 0; i < 26; i++)
                Keys[4 + i] = ((char)('A' + i)).ToString();
            for (int i = 0; i < 9; i++)
                Keys[0x1E + i] = (i + 1).ToString();
            Keys[0x27] = "0";
            string[] a = (
                "Enter,Esc,Backspace,Tab,Space,-,=,[,],\\,#,;,',`,\u002C,.,/,Caps Lock,"
                    + "F1,F2,F3,F4,F5,F6,F7,F8,F9,F10,F11,F12,"
                    + "Print Screen,Scroll Lock,Pause,Insert,Home,Page Up,Delete,End,Page Down,→,←,↓,↑,"
                    + "Num Lock,Num /,Num *,Num -,Num +,Num Enter,"
                    + "Num 1,Num 2,Num 3,Num 4,Num 5,Num 6,Num 7,Num 8,Num 9,Num 0,Num ."
            ).Replace("`,,,", "`,\u0001,").Split(',');
            for (int i = 0; i < a.Length; i++)
                Keys[0x28 + i] = a[i] == "\u0001" ? "," : a[i];
            Keys[0x64] = "\\ ";
            Keys[0x65] = "Menu key";
            for (int i = 0; i < 8; i++)
                Keys[0xE0 + i] = ModNames[i];
        }

        public static bool Known(string kind) {
            return kind == "key" || kind == "media" || kind == "mouse" || kind == "wheel" || kind == "pad";
        }

        public static string Mods(int m) {
            string s = "";
            for (int i = 0; i < 8; i++)
                if ((m >> i & 1) != 0)
                    s += ModNames[i] + " + ";
            return s;
        }

        public static string Of(string kind, int c) {
            string s;
            if (kind == "key") return Keys.TryGetValue(c, out s) ? s : "Key " + c;
            if (kind == "media")
                return Media.Where(x => x.Key == c).Select(x => x.Value).FirstOrDefault() ?? "Media " + c;
            var l = kind == "mouse" ? MouseButtons : kind == "wheel" ? Wheel : Buttons;
            return c >= 0 && c < l.Length ? l[c] : "?";
        }

        // The app's own name of a button on the controller -> the name printed on it.
        public static string Pad(string t) {
            switch (t) {
                case "L": return "LB";
                case "R": return "RB";
                case "L2": return "LT";
                case "R2": return "RT";
                case "SELECT": return "View";
                case "START": return "Menu";
                case "AS_P1": return "PR";
                case "AS_P2": return "PL";
                case "AS_P3": return "L4";
                case "AS_P4": return "R4";
                default: return t;
            }
        }
    }
}
