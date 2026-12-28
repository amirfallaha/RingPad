// Small building blocks in the look of the app, and the two choosers (keyboard and mouse).
using System;
using System.Collections.Generic;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;

namespace RingPad {
    static class Ui {
        static Brush B(string c) {
            var b = new SolidColorBrush((Color)ColorConverter.ConvertFromString(c));
            b.Freeze();
            return b;
        }

        public static readonly Brush Blue = B("#80D5FF"), Fill = B("#296785"), Grey = B("#BBBBBB"),
            Dim = B("#8A8A8A"), Line = B("#333333"), Key = B("#2A2A2A"), Over = B("#3D3D3D"),
            Back = B("#171717"), Panel = B("#202020"), Orange = B("#DB9B34");

        public static readonly FontFamily Font = new FontFamily("Arial,Microsoft YaHei");

        public static TextBlock Text(string s, double size, Brush c) {
            return new TextBlock { Text = s, FontSize = size, FontFamily = Font, Foreground = c };
        }

        public static void Look(Border b, bool on) {
            b.Background = on ? Fill : Key;
            var t = b.Child as TextBlock;
            if (t != null)
                t.Foreground = on ? Brushes.White : Grey;
            b.Tag = on;
        }

        // A flat button; it also works with Tab and Enter / Space.
        public static Border Button(string s, double width, Action click) {
            var t = Text(s, 14, Grey);
            t.HorizontalAlignment = HorizontalAlignment.Center;
            t.VerticalAlignment = VerticalAlignment.Center;
            t.TextTrimming = TextTrimming.CharacterEllipsis;
            var b = new Border {
                Child = t, Background = Key, CornerRadius = new CornerRadius(4), Width = width, Height = 32,
                Cursor = Cursors.Hand, Focusable = true, BorderThickness = new Thickness(1),
                BorderBrush = Brushes.Transparent, Tag = false, SnapsToDevicePixels = true
            };
            bool down = false;
            b.MouseEnter += delegate {
                if (!true.Equals(b.Tag))
                    b.Background = Over;
            };
            b.MouseLeave += delegate {
                down = false;
                if (!true.Equals(b.Tag))
                    b.Background = Key;
            };
            b.GotKeyboardFocus += delegate { b.BorderBrush = Blue; };
            b.LostKeyboardFocus += delegate { b.BorderBrush = Brushes.Transparent; };
            b.MouseLeftButtonDown += (o, e) => {
                down = true;
                e.Handled = true;
            };
            b.MouseLeftButtonUp += (o, e) => {
                if (down) {
                    down = false;
                    e.Handled = true;
                    Addon.Try(click);
                }
            };
            b.KeyDown += (o, e) => {
                if ((e.Key == System.Windows.Input.Key.Enter || e.Key == System.Windows.Input.Key.Space)
                    && !e.IsRepeat) {
                    e.Handled = true;
                    Addon.Try(click);
                }
            };
            return b;
        }

        public static TextBox Box(string s, double width, Action<string> changed) {
            var b = new TextBox {
                Text = s,
                Width = width,
                Height = 28,
                FontSize = 14,
                FontFamily = Font,
                Foreground = Brushes.White,
                CaretBrush = Brushes.White,
                Background = Key,
                BorderBrush = Line,
                BorderThickness = new Thickness(1),
                VerticalContentAlignment = VerticalAlignment.Center,
                Padding = new Thickness(4, 0, 4, 0),
                Style = null
            };
            b.TextChanged += delegate {
                Addon.Try(delegate { changed(b.Text); });
            };
            return b;
        }

        public static TextBox Number(int v, double width, bool minus, int max, Action<int> changed) {
            var b = Box(v.ToString(), width, s => {
                int n;
                if (int.TryParse(s, out n))
                    changed(Math.Max(minus ? -max : 0, Math.Min(max, n)));
            });
            b.MaxLength = 6;
            b.TextAlignment = TextAlignment.Center;
            b.PreviewTextInput += (o, e) => {
                e.Handled = e.Text.Any(c => !(c >= '0' && c <= '9' || minus && c == '-'));
            };
            b.LostFocus += delegate {
                int n;
                if (!int.TryParse(b.Text, out n))
                    b.Text = "0";
                else
                    b.Text = Math.Max(minus ? -max : 0, Math.Min(max, n)).ToString();
            };
            return b;
        }

        // Several buttons of which one is on.
        public class Segment {
            public readonly StackPanel View = new StackPanel { Orientation = Orientation.Horizontal };
            readonly List<Border> all = new List<Border>();
            readonly Action<int> pick;

            public Segment(string[] names, double width, Action<int> pick) {
                this.pick = pick;
                for (int i = 0; i < names.Length; i++) {
                    int n = i;
                    var b = Button(names[i], width, delegate { Select(n); });
                    b.Margin = new Thickness(i == 0 ? 0 : 6, 0, 0, 0);
                    all.Add(b);
                    View.Children.Add(b);
                }
            }

            public void Show(int n) {
                for (int i = 0; i < all.Count; i++)
                    Look(all[i], i == n);
            }

            public void Select(int n) {
                Show(n);
                pick(n);
            }
        }
    }

    static class Pickers {
        const double U = 44;  // one key, with the gap

        // rows of "code:width"; "_" is a gap. Main block, then arrows block, then number block.
        static readonly string[] Main = {
            "29:1 _:1 3A:1 3B:1 3C:1 3D:1 _:.5 3E:1 3F:1 40:1 41:1 _:.5 42:1 43:1 44:1 45:1",
            "35:1 1E:1 1F:1 20:1 21:1 22:1 23:1 24:1 25:1 26:1 27:1 2D:1 2E:1 2A:2",
            "2B:1.5 14:1 1A:1 08:1 15:1 17:1 1C:1 18:1 0C:1 12:1 13:1 2F:1 30:1 31:1.5",
            "39:1.75 04:1 16:1 07:1 09:1 0A:1 0B:1 0D:1 0E:1 0F:1 33:1 34:1 28:2.25",
            "E1:2.25 1D:1 1B:1 06:1 19:1 05:1 11:1 10:1 36:1 37:1 38:1 E5:2.75",
            "E0:1.25 E3:1.25 E2:1.25 2C:6.25 E6:1.25 E7:1.25 65:1.25 E4:1.25"
        };

        static readonly string[] Nav = {
            "46:1 47:1 48:1", "49:1 4A:1 4B:1", "4C:1 4D:1 4E:1", "", "_:1 52:1", "50:1 51:1 4F:1"
        };

        static readonly string[] Num = {
            "", "53:1 54:1 55:1 56:1", "5F:1 60:1 61:1 57:1", "5C:1 5D:1 5E:1", "59:1 5A:1 5B:1 58:1",
            "62:2 63:1"
        };

        static readonly Dictionary<int, string> Short = new Dictionary<int, string> {
            { 0x2A, "Back" }, { 0x39, "Caps" }, { 0x46, "PrtSc" }, { 0x47, "ScrLk" }, { 0x49, "Ins" },
            { 0x4B, "PgUp" }, { 0x4C, "Del" }, { 0x4E, "PgDn" }, { 0x53, "Num" }, { 0x54, "/" },
            { 0x55, "*" }, { 0x56, "-" }, { 0x57, "+" }, { 0x58, "Ent" }, { 0x59, "1" }, { 0x5A, "2" },
            { 0x5B, "3" }, { 0x5C, "4" }, { 0x5D, "5" }, { 0x5E, "6" }, { 0x5F, "7" }, { 0x60, "8" },
            { 0x61, "9" }, { 0x62, "0" }, { 0x63, "." }, { 0x65, "Menu" }, { 0xE4, "Ctrl" },
            { 0xE5, "Shift" }, { 0xE6, "Alt" }, { 0xE7, "Win" }
        };

        public static FrameworkElement Keyboard(Assign now, bool combos, Action<Assign> pick) {
            var v = new StackPanel();
            int mods = now != null && now.Kind == "key" ? now.Mods : 0;
            if (combos) {
                var h = new StackPanel {
                    Orientation = Orientation.Horizontal,
                    HorizontalAlignment = HorizontalAlignment.Center,
                    Margin = new Thickness(0, 0, 0, 18)
                };
                var lead = Ui.Text("Together with", 14, Ui.Dim);
                lead.VerticalAlignment = VerticalAlignment.Center;
                lead.Margin = new Thickness(0, 0, 6, 0);
                h.Children.Add(lead);
                for (int i = 0; i < 4; i++) {
                    int bit = 1 << i;
                    Border b = null;
                    b = Ui.Button(new[] { "Ctrl", "Shift", "Alt", "Win" }[i], 64, delegate {
                        mods ^= bit;
                        Ui.Look(b, (mods & bit) != 0);
                    });
                    b.Height = 28;
                    b.Margin = new Thickness(6, 0, 0, 0);
                    Ui.Look(b, (mods & bit) != 0);
                    h.Children.Add(b);
                }
                v.Children.Add(h);
            }
            var c = new Canvas { Width = 15 * U + 3 * U + 4 * U + 44, Height = 6 * U + 8 };
            int block = 0;
            foreach (var rows in new[] { Main, Nav, Num }) {
                double left = block == 0 ? 0 : block == 1 ? 15 * U + 22 : 18 * U + 44;
                block++;
                for (int r = 0; r < rows.Length; r++) {
                    double x = left;
                    foreach (
                        string p in rows[r].Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries)
                    ) {
                        var q = p.Split(':');
                        double w = double.Parse(q[1], System.Globalization.CultureInfo.InvariantCulture) * U;
                        if (q[0] != "_") {
                            int code = Convert.ToInt32(q[0], 16);
                            string s;
                            if (!Short.TryGetValue(code, out s))
                                s = Names.Of("key", code);
                            Put(
                                c,
                                s,
                                x,
                                r * U + (r > 0 ? 8 : 0),
                                w,
                                now != null && now.Kind == "key" && now.Code == code,
                                delegate { pick(new Assign { Kind = "key", Code = code, Mods = mods }); },
                                Names.Of("key", code)
                            );
                        }
                        x += w;
                    }
                }
            }
            v.Children.Add(new Viewbox { Child = c, StretchDirection = StretchDirection.DownOnly });
            var m = new StackPanel {
                Orientation = Orientation.Horizontal,
                HorizontalAlignment = HorizontalAlignment.Center,
                Margin = new Thickness(0, 18, 0, 0)
            };
            foreach (var k in Names.Media) {
                int code = k.Key;
                var b = Ui.Button(k.Value, 108, delegate {
                    pick(new Assign { Kind = "media", Code = code });
                });
                b.Margin = new Thickness(3, 0, 3, 0);
                Ui.Look(b, now != null && now.Kind == "media" && now.Code == code);
                m.Children.Add(b);
            }
            v.Children.Add(m);
            return v;
        }

        static void Put(Canvas c, string s, double x, double y, double w, bool on, Action click, string tip) {
            var b = Ui.Button(s, w - 4, click);
            b.Height = U - 4;
            b.ToolTip = tip;
            ((TextBlock)b.Child).FontSize = s.Length > 2 ? 12 : 14;
            if (on)
                Ui.Look(b, true);
            Canvas.SetLeft(b, x);
            Canvas.SetTop(b, y);
            c.Children.Add(b);
        }

        // move: only in a macro (a movement needs a length), otherwise null.
        public static FrameworkElement Mouse(Assign now, Action<Assign> pick, Action<int, int, int> move) {
            var v = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center };
            v.Children.Add(Row("mouse", Names.MouseButtons, new[] { 0, 2, 1 }, now, pick));
            v.Children.Add(Row("wheel", Names.Wheel, new[] { 0, 1, 2, 3 }, now, pick));
            if (move != null) {
                int x = 100, y = 0, ms = 200;
                var h = new StackPanel {
                    Orientation = Orientation.Horizontal,
                    HorizontalAlignment = HorizontalAlignment.Center,
                    Margin = new Thickness(0, 22, 0, 0)
                };
                Action<string> word = s => {
                    var t = Ui.Text(s, 14, Ui.Dim);
                    t.VerticalAlignment = VerticalAlignment.Center;
                    t.Margin = new Thickness(10, 0, 8, 0);
                    h.Children.Add(t);
                };
                word("Move   right");
                h.Children.Add(Ui.Number(x, 64, true, 30000, n => x = n));
                word("down");
                h.Children.Add(Ui.Number(y, 64, true, 30000, n => y = n));
                word("in");
                h.Children.Add(Ui.Number(ms, 64, false, 60000, n => ms = n));
                word("ms");
                h.Children.Add(Ui.Button("Add movement", 130, delegate { move(x, y, ms); }));
                v.Children.Add(h);
            }
            return v;
        }

        static FrameworkElement Row(
            string kind, string[] names, int[] order, Assign now, Action<Assign> pick
        ) {
            var h = new StackPanel {
                Orientation = Orientation.Horizontal,
                HorizontalAlignment = HorizontalAlignment.Center,
                Margin = new Thickness(0, 5, 0, 5)
            };
            foreach (int i in order) {
                int code = i;
                var b = Ui.Button(names[i], 130, delegate { pick(new Assign { Kind = kind, Code = code }); });
                b.Height = 48;
                b.Margin = new Thickness(5, 0, 5, 0);
                Ui.Look(b, now != null && now.Kind == kind && now.Code == code);
                h.Children.Add(b);
            }
            return h;
        }

        public static FrameworkElement Pad(Action<Assign> pick) {
            var w = new WrapPanel { Width = 6 * 74, HorizontalAlignment = HorizontalAlignment.Center };
            for (int i = 0; i < Names.Buttons.Length; i++) {
                int code = i;
                var b = Ui.Button(Names.Buttons[i], 66, delegate {
                    pick(new Assign { Kind = "pad", Code = code });
                });
                b.Height = 44;
                b.Margin = new Thickness(4);
                w.Children.Add(b);
            }
            return w;
        }
    }
}
