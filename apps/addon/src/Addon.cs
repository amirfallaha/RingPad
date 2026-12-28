// Add-on for the 8BitDo Ultimate Software V2: keyboard, mouse and PC macros for the extra buttons.
// It is loaded beside the app (DOTNET_STARTUP_HOOKS, set by RingPad.exe) and changes no file of it.
// Choices are kept in our own folder; Device.cs puts them into the controller, but only
// into one with the RingPad program.
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Data;
using System.Windows.Media;
using System.Windows.Shapes;
using System.Windows.Threading;

internal class StartupHook {
    public static void Initialize() {
        try { RingPad.Addon.Start(); } catch { }
    }
}

namespace RingPad {
    // Reading the app's own objects by name. A name that is missing gives null, so another
    // app version just shows no add-on.
    static class R {
        const BindingFlags F = BindingFlags.Instance
            | BindingFlags.Static
            | BindingFlags.Public
            | BindingFlags.NonPublic
            | BindingFlags.DeclaredOnly;

        static readonly Dictionary<string, FieldInfo> fields = new Dictionary<string, FieldInfo>();
        static Assembly app;

        public static Type Type(string name) {
            if (app == null)
                app = AppDomain.CurrentDomain.GetAssemblies().FirstOrDefault(
                    a => a.GetName().Name == "8BitDo Ultimate Software V2"
                );
            return app == null ? null : app.GetType("AdvanceSuper." + name);
        }

        static FieldInfo Find(Type t, string name) {
            string key = t.FullName + "." + name;
            FieldInfo f;
            if (fields.TryGetValue(key, out f)) return f;
            for (Type x = t; x != null && f == null; x = x.BaseType)
                f = x.GetField(name, F);
            fields[key] = f;
            return f;
        }

        public static object Get(object o, string name) {
            if (o == null) return null;
            var f = Find(o.GetType(), name);
            return f == null ? null : f.GetValue(o);
        }

        public static object Static(string type, string name) {
            var t = Type(type);
            if (t == null) return null;
            var f = Find(t, name);
            return f == null ? null : f.GetValue(null);
        }

        public static FieldInfo Field(string type, string name) {
            var t = Type(type);
            return t == null ? null : Find(t, name);
        }

        public static object Ask(string type, string name) {
            var t = Type(type);
            var m = t == null ? null : t.GetMethod(name, F, null, System.Type.EmptyTypes, null);
            return m == null ? null : m.Invoke(null, null);
        }

        public static void Call(object o, string name) {
            var m = o.GetType().GetMethod(name, F, null, System.Type.EmptyTypes, null);
            if (m != null)
                m.Invoke(o, null);
        }
    }

    static class Addon {
        public static string Dir;
        static bool busy;
        static int errors;
        static object lastPanel, macroPage;
        static Border newMacro;

        public static void Start() {
            // programs started by the app do not load the add-on
            Environment.SetEnvironmentVariable("DOTNET_STARTUP_HOOKS", null);
            Dir = System.IO.Path.GetDirectoryName(typeof(Addon).Assembly.Location);
            Store.Dir = Environment.GetEnvironmentVariable("RINGPAD_DATA")
                ?? System.IO.Path.Combine(Dir, "data");
            // a test never reaches a real controller
            if (Environment.GetEnvironmentVariable("RINGPAD_BENCH") != null) {
                Device.Paths = () => new string[0];
                return;
            }
            if (
                Environment.GetCommandLineArgs()[0].IndexOf(
                    "8BitDo Ultimate Software V2", StringComparison.OrdinalIgnoreCase
                ) < 0
            )
                return;
            var t = new Thread(Wait);
            t.IsBackground = true;
            t.Start();
        }

        static void Wait() {
            for (int i = 0; i < 1200; i++) {
                Thread.Sleep(50);
                var a = Application.Current;
                if (a == null) continue;
                bool done = false;
                try {
                    a.Dispatcher.Invoke(
                        new Action(delegate {
                            if (a.MainWindow != null) {
                                Attach(a.MainWindow);
                                done = true;
                            }
                        })
                    );
                } catch (Exception e) {
                    Log(e);
                    return;
                }
                if (done) return;
            }
        }

        public static void Attach(FrameworkElement w) {
            w.LayoutUpdated += Sync;
            Store.Changed = delegate {
                w.Dispatcher.BeginInvoke(new Action(delegate { Sync(null, null); }));
            };
            System.Windows.Input.MouseButtonEventHandler touch = delegate { Device.Touch(); };
            w.AddHandler(UIElement.PreviewMouseDownEvent, touch, true);
            w.AddHandler(UIElement.PreviewMouseUpEvent, touch, true);
        }

        public static void Log(Exception e) {
            try {
                string f = System.IO.Path.Combine(Store.Dir, "errors.txt");
                Directory.CreateDirectory(Store.Dir);
                if (!File.Exists(f) || new FileInfo(f).Length < 200000)
                    File.AppendAllText(f, DateTime.Now.ToString("s") + " " + e + "\r\n");
            } catch { }
        }

        // Runs one of our own actions; a mistake of ours must never close the app.
        public static void Try(Action a) {
            try { a(); } catch (Exception e) { Log(e); }
        }

        // After every layout pass (before it is painted) our parts are put where they belong.
        static void Sync(object s, EventArgs e) {
            if (busy || errors > 20) return;
            busy = true;
            try {
                object pid = R.Static("Hid.VIDPID", "PID_Current");
                if (pid == null || !pid.Equals(R.Static("Hid.VIDPID", "PID_Ultimate2"))) return;
                Try(Renames);
                Try(Device.Update);
                var page = R.Static("Data.S_Const", "settingMenuView");
                if (page == null) return;
                Store.Profile = (R.Get(page, "currentname") as string) ?? "";
                Line(page);
                var map = R.Static("Data.S_Const", "mappingView");
                if (map != null)
                    Labels(map, 150, null);
                var mac = R.Static("Data.S_Const", "macroView");
                if (mac != null) {
                    var open = R.Get(mac, "Macro_Grid") as UIElement;
                    Labels(
                        mac,
                        100,
                        open != null && open.Visibility == Visibility.Visible
                            ? R.Get(mac, "type_temp").ToString()
                            : null
                    );
                    MacroList(mac, page);
                }
                var panel = R.Static("Data.S_Const", "mappingSettingController");
                if (panel != null && !ReferenceEquals(panel, lastPanel)) {
                    lastPanel = panel;
                    Choices(panel, page);
                }
            } catch (Exception x) {
                errors++;
                Log(x);
            } finally {
                busy = false;
            }
        }

        // ---- a profile gets another name, or is copied, in the app: its keys go along ----
        static object dialog;
        static string oldName;
        static HashSet<string> before;
        static bool pending;

        // The names in use: the controller's three places, and the profiles kept as files
        // (in the folder of the mode in use).
        static HashSet<string> Present(out bool controller) {
            var s = new HashSet<string>();
            foreach (string f in new[] { "filename1", "filename2", "filename3" }) {
                string n = R.Static("Data.S_FileName", f) as string;
                if (!string.IsNullOrEmpty(n))
                    s.Add(n);
            }
            controller = s.Count > 0;
            string d = R.Get(R.Static("Data.S_Const", "platFormView"), "path") as string;
            if (d != null)
                d += R.Ask("Tools.S_File", "getFiles") as string;
            if (d != null && Directory.Exists(d))
                foreach (string f in Directory.GetFiles(d, "*.ini"))
                    s.Add(System.IO.Path.GetFileNameWithoutExtension(f));
            return s;
        }

        static void Renames() {
            object d = R.Static("Data.S_Const", "renameDialog");
            bool known;
            if (d == null) return;
            if (!ReferenceEquals(d, dialog)) {
                dialog = d;
                oldName = R.Get(d, "name") as string;
                pending = !string.IsNullOrEmpty(oldName);
                if (pending)
                    before = Present(out known);
                return;
            }
            if (!pending) return;
            var box = R.Get(d, "MacroText") as TextBox;
            string now = box == null ? "" : box.Text;
            var names = Present(out known);
            if (now != oldName && names.Contains(now) && !before.Contains(now)) {
                pending = false;
                Store.Rename(oldName, now, !known || names.Contains(oldName));
                return;
            }
            // closed without a new name
            var place = R.Get(R.Static("Data.S_Const", "mainWindow"), "contentDialog") as ContentControl;
            if (place == null || place.Content == null)
                pending = false;
        }

        // ---- where the choices are kept now: one line at the foot of the page ----
        static object linePage;

        static void Line(object page) {
            if (ReferenceEquals(page, linePage)) return;
            var grid = R.Get(page, "mainGird") as Grid;
            if (grid == null) return;
            linePage = page;
            var l = new StateLine(true) {
                HorizontalAlignment = HorizontalAlignment.Center,
                VerticalAlignment = VerticalAlignment.Bottom,
                Margin = new Thickness(0, 0, 0, 12)
            };
            if (grid.RowDefinitions.Count > 1)
                Grid.SetRowSpan(l, grid.RowDefinitions.Count);
            if (grid.ColumnDefinitions.Count > 1)
                Grid.SetColumnSpan(l, grid.ColumnDefinitions.Count);
            grid.Children.Add(l);
        }

        // ---- names on the picture of the controller ----
        class Shown {
            public object First;
            public int Version = -1;
            public string Profile, Chosen;
            public Dictionary<object, Brush> Lines = new Dictionary<object, Brush>();
        }

        static readonly Dictionary<object, Shown> shown = new Dictionary<object, Shown>();

        static void Labels(object view, double width, string chosen) {
            var list = R.Get(view, "S_Mapping") as IList;
            var canvas = R.Get(view, "myCanvas") as Canvas;
            if (list == null || canvas == null || list.Count == 0) return;
            Shown st;
            if (!shown.TryGetValue(view, out st)) {
                if (shown.Count > 8)
                    shown.Clear();
                shown[view] = st = new Shown();
            }
            object first = R.Get(list[0], "button");
            if (first == null) return;
            if (ReferenceEquals(first, st.First)
                && st.Version == Store.Version
                && st.Profile == Store.Profile
                && st.Chosen == chosen)
                return;
            if (!ReferenceEquals(first, st.First))
                st.Lines.Clear();
            st.First = first;
            st.Version = Store.Version;
            st.Profile = Store.Profile;
            st.Chosen = chosen;
            var labels = canvas.Children.OfType<Border>().Where(x => "ringpad".Equals(x.Tag)).ToList();
            foreach (var old in labels)
                canvas.Children.Remove(old);
            foreach (object m in list) {
                var b = R.Get(m, "button") as Button;
                var img = R.Get(m, "image") as Image;
                var line = R.Get(m, "polyline") as Polyline;
                if (b == null || img == null) continue;
                string type = R.Get(m, "type").ToString();
                var a = Store.Get(type);
                Brush was;
                if (a == null) {
                    img.Opacity = 1;
                    b.Opacity = 1;
                    if (line != null && st.Lines.TryGetValue(b, out was)) {
                        line.Stroke = was;
                        st.Lines.Remove(b);
                    }
                    continue;
                }
                img.Opacity = 0;
                b.Opacity = 0;
                if (line != null) {
                    if (!st.Lines.ContainsKey(b))
                        st.Lines[b] = line.Stroke;
                    line.Stroke = Ui.Blue;
                }
                bool right = R.Get(m, "buttonDirection").ToString() != "0"
                    && Convert.ToInt32(R.Get(m, "buttonDirection")) == 1;
                var word = Ui.Text(a.ToString(), 15, Ui.Blue);
                word.TextTrimming = TextTrimming.CharacterEllipsis;
                word.VerticalAlignment = VerticalAlignment.Center;
                var t = new Border {
                    Tag = "ringpad", Child = word, MaxWidth = width, Height = 32,
                    Padding = new Thickness(6, 0, 6, 0), BorderThickness = new Thickness(1),
                    Background = Brushes.Transparent, ToolTip = a.ToString(),
                    Cursor = System.Windows.Input.Cursors.Hand
                };
                Brush edge = type == chosen ? Brushes.White : Brushes.Transparent;
                t.BorderBrush = edge;
                t.MouseEnter += delegate { t.BorderBrush = Ui.Dim; };
                t.MouseLeave += delegate { t.BorderBrush = edge; };
                t.Measure(new Size(width, 32));
                double iw = double.IsNaN(img.Width) ? 40 : img.Width,
                    ih = double.IsNaN(img.Height) ? 40 : img.Height, x = Canvas.GetLeft(img),
                    y = Canvas.GetTop(img);
                Canvas.SetLeft(t, right ? x : x + iw - t.DesiredSize.Width);
                Canvas.SetTop(t, y + ih / 2 - 16);
                t.SetBinding(UIElement.VisibilityProperty, new Binding("Visibility") { Source = img });
                t.MouseLeftButtonUp += delegate {
                    b.RaiseEvent(
                        new RoutedEventArgs(System.Windows.Controls.Primitives.ButtonBase.ClickEvent, b)
                    );
                };
                canvas.Children.Add(t);
            }
        }

        // ---- Mapping: Controller / Keyboard / Mouse above the app's own choices ----
        static void Choices(object panel, object page) {
            var grid = R.Get(panel, "myGrid") as Grid;
            var canvas = R.Get(panel, "myCanvas") as Canvas;
            if (grid == null || canvas == null) return;
            var pad = (canvas.Parent as FrameworkElement) ?? canvas;
            string type = R.Get(panel, "setTypeKeymap").ToString();
            var now = Store.Get(type);
            var host = new Grid {
                HorizontalAlignment = HorizontalAlignment.Center,
                VerticalAlignment = VerticalAlignment.Center,
                Margin = new Thickness(40, now == null ? 110 : 160, 40, 40)
            };
            var head = new StackPanel {
                HorizontalAlignment = HorizontalAlignment.Center,
                VerticalAlignment = VerticalAlignment.Top,
                Margin = new Thickness(0, 28, 0, 0)
            };
            var name = Ui.Text(Names.Pad(type), 22, Brushes.White);
            name.HorizontalAlignment = HorizontalAlignment.Center;
            name.Margin = new Thickness(0, 0, 0, 16);
            head.Children.Add(name);
            Action close = delegate { R.Call(page, "RemoveView"); };
            Action<Assign> pick = a => Try(delegate {
                Store.Set(type, a);
                close();
            });
            Ui.Segment tabs = null;
            tabs = new Ui.Segment(
                new[] { "Controller", "Keyboard", "Mouse" },
                112,
                i => Try(delegate {
                    pad.Visibility = i == 0 ? Visibility.Visible : Visibility.Hidden;
                    host.Children.Clear();
                    if (i == 0) return;
                    var v = new StackPanel();
                    v.Children.Add(
                        i == 1 ? Pickers.Keyboard(now, true, pick) : Pickers.Mouse(now, pick, null)
                    );
                    host.Children.Add(v);
                })
            );
            head.Children.Add(tabs.View);
            if (now != null) {
                var line = new StackPanel {
                    Orientation = Orientation.Horizontal,
                    HorizontalAlignment = HorizontalAlignment.Center,
                    Margin = new Thickness(0, 14, 0, 0)
                };
                var what = Ui.Text("Now:  " + now, 14, Ui.Blue);
                what.VerticalAlignment = VerticalAlignment.Center;
                line.Children.Add(what);
                var off = Ui.Button("Back to original", 130, delegate {
                    Store.Set(type, null);
                    close();
                });
                off.Margin = new Thickness(16, 0, 0, 0);
                line.Children.Add(off);
                head.Children.Add(line);
            }
            grid.Children.Add(host);
            grid.Children.Add(head);
            grid.Children.Add(new StateLine(false) {
                HorizontalAlignment = HorizontalAlignment.Center,
                VerticalAlignment = VerticalAlignment.Bottom,
                Margin = new Thickness(0, 0, 0, 14)
            });
            // choosing one of the app's own buttons takes ours away
            var own = R.Get(panel, "buttons") as IList;
            if (own != null)
                foreach (var o in own) {
                    var b = o as Button;
                    if (b != null)
                        b.Click += delegate {
                            Try(delegate { Store.Set(type, null); });
                        };
                }
            tabs.Select(
                now == null || now.Kind == "macro" ? 0 : now.Kind == "mouse" || now.Kind == "wheel" ? 2 : 1
            );
        }

        // ---- Macros: our macros under the app's own ----
        static object listState;
        static string listKey;

        static void MacroList(object view, object page) {
            var box = R.Get(view, "Macro_Grid") as Grid;
            var items = R.Get(view, "MyCanvas") as Grid;
            var scroll = R.Get(view, "scroll") as FrameworkElement;
            if (box == null || items == null || scroll == null || box.Visibility != Visibility.Visible)
                return;
            if (!ReferenceEquals(macroPage, view)) {
                macroPage = view;
                listKey = null;
                newMacro = Ui.Button("New keyboard + mouse macro", 222, delegate { Edit(page, null); });
                newMacro.Height = 36;
                ((TextBlock)newMacro.Child).FontSize = 12;
                ((TextBlock)newMacro.Child).Foreground = Ui.Dim;
                newMacro.CornerRadius = new CornerRadius(18);
                newMacro.HorizontalAlignment = HorizontalAlignment.Left;
                newMacro.VerticalAlignment = VerticalAlignment.Top;
                newMacro.Margin = new Thickness(48, 44, 0, 0);
                box.Children.Add(newMacro);
                var holder = scroll.Parent as FrameworkElement;
                if (holder != null && !double.IsNaN(holder.Height) && holder.Height > 120)
                    holder.Height -= 44;
            }
            string type = R.Get(view, "type_temp").ToString(),
                key = Store.Version + "|" + Store.Profile + "|" + type;
            var mine = items.Children.OfType<Grid>().Where(g => "ringpad".Equals(g.Tag)).ToList();
            object state = items.Children.Cast<UIElement>().FirstOrDefault(c => !mine.Contains(c));
            if (key == listKey
                && ReferenceEquals(state, listState)
                && (mine.Count > 0 || Store.Macros().Count == 0))
                return;
            listKey = key;
            listState = state;
            foreach (var g in mine)
                items.Children.Remove(g);
            double y = 0;
            foreach (FrameworkElement c in items.Children)
                if (!double.IsNaN(c.Height))
                    y = Math.Max(y, c.Margin.Top + c.Height + 8);
            var set = Store.Get(type);
            foreach (string n in Store.Macros()) {
                string macro = n;
                bool on = set != null && set.Kind == "macro" && set.Name == macro;
                var row = new Grid {
                    Tag = "ringpad",
                    Width = 224,
                    Height = 36,
                    Margin = new Thickness(48, y, 0, 0),
                    HorizontalAlignment = HorizontalAlignment.Left,
                    VerticalAlignment = VerticalAlignment.Top,
                    Background = Brushes.Transparent
                };
                var hit = new Grid {
                    Width = 176,
                    HorizontalAlignment = HorizontalAlignment.Left,
                    Background = Brushes.Transparent,
                    Cursor = System.Windows.Input.Cursors.Hand
                };
                var t = Ui.Text(macro, 14, on ? Ui.Blue : Ui.Dim);
                t.Margin = new Thickness(12, 0, 34, 0);
                t.VerticalAlignment = VerticalAlignment.Center;
                t.TextTrimming = TextTrimming.CharacterEllipsis;
                hit.Children.Add(t);
                var pc = Ui.Text("PC", 11, Ui.Blue);
                pc.HorizontalAlignment = HorizontalAlignment.Right;
                pc.VerticalAlignment = VerticalAlignment.Center;
                pc.Margin = new Thickness(0, 0, 8, 0);
                hit.Children.Add(pc);
                hit.Children.Add(new Border {
                    Height = 1,
                    VerticalAlignment = VerticalAlignment.Bottom,
                    Background = on ? Ui.Blue : Ui.Line
                });
                hit.MouseEnter += delegate {
                    if (!on)
                        t.Foreground = Brushes.White;
                };
                hit.MouseLeave += delegate {
                    if (!on)
                        t.Foreground = Ui.Dim;
                };
                hit.MouseLeftButtonUp += delegate {
                    Try(delegate {
                        Store.Set(type, on ? null : new Assign { Kind = "macro", Name = macro });
                    });
                };
                var dots = new Border {
                    Width = 36,
                    HorizontalAlignment = HorizontalAlignment.Right,
                    Background = Brushes.Transparent,
                    Cursor = System.Windows.Input.Cursors.Hand,
                    Child = new TextBlock {
                        Text = "•••",
                        Foreground = Ui.Dim,
                        FontSize = 13,
                        HorizontalAlignment = HorizontalAlignment.Center,
                        VerticalAlignment = VerticalAlignment.Center
                    }
                };
                dots.MouseLeftButtonUp += delegate {
                    Try(delegate { Menu(dots, page, macro); });
                };
                row.Children.Add(hit);
                row.Children.Add(dots);
                items.Children.Add(row);
                y += 44;
            }
            int count = Store.Macros().Count;
            if (count == 0) return;
            var last = new Grid {
                Tag = "ringpad",
                Width = 224,
                Height = 36,
                Margin = new Thickness(48, y + 8, 0, 0),
                HorizontalAlignment = HorizontalAlignment.Left,
                VerticalAlignment = VerticalAlignment.Top
            };
            bool sure = false;
            Border all = null;
            Action<bool> ask = q => {
                sure = q;
                var t = (TextBlock)all.Child;
                t.Text = q
                    ? (count == 1 ? "Delete it for good?" : "Delete all " + count + " for good?")
                    : "Delete all PC macros";
                t.Foreground = q ? Ui.Orange : Ui.Dim;
            };
            all = Ui.Button("", 222, delegate {
                if (sure)
                    Store.DeleteAll();
                else
                    ask(true);
            });
            all.Height = 32;
            ((TextBlock)all.Child).FontSize = 12;
            ask(false);
            all.ToolTip = "Only the keyboard + mouse macros. The app's own macros stay.";
            all.MouseLeave += delegate { ask(false); };
            all.LostKeyboardFocus += delegate { ask(false); };
            last.Children.Add(all);
            items.Children.Add(last);
        }

        static void Menu(FrameworkElement at, object page, string macro) {
            var p = new System.Windows.Controls.Primitives.Popup {
                PlacementTarget = at,
                Placement = System.Windows.Controls.Primitives.PlacementMode.Bottom,
                StaysOpen = false,
                AllowsTransparency = true
            };
            var s = new StackPanel();
            bool sure = false;
            Border del = null;
            s.Children.Add(
                Ui.Button("Edit", 120, delegate {
                    p.IsOpen = false;
                    Edit(page, macro);
                })
            );
            s.Children.Add(
                Ui.Button("Copy", 120, delegate {
                    p.IsOpen = false;
                    var m = Store.Load(macro);
                    m.Name = Store.Free(macro);
                    Store.Save(m, null);
                })
            );
            del = Ui.Button("Delete", 120, delegate {
                if (!sure) {
                    sure = true;
                    ((TextBlock)del.Child).Text = "Delete for good?";
                    ((TextBlock)del.Child).Foreground = Ui.Orange;
                    return;
                }
                p.IsOpen = false;
                Store.Delete(macro);
            });
            s.Children.Add(del);
            p.Child = new Border {
                Background = Ui.Panel, BorderBrush = Ui.Line, BorderThickness = new Thickness(1),
                CornerRadius = new CornerRadius(6), Padding = new Thickness(4), Child = s
            };
            p.IsOpen = true;
        }

        public static void Edit(object page, string macro) {
            var grid = R.Get(page, "mainGird") as Grid;
            if (grid == null) return;
            Editor ed = null;
            ed = new Editor(macro == null ? null : Store.Load(macro), delegate { grid.Children.Remove(ed); });
            if (grid.RowDefinitions.Count > 1)
                Grid.SetRowSpan(ed, grid.RowDefinitions.Count);
            if (grid.ColumnDefinitions.Count > 1)
                Grid.SetColumnSpan(ed, grid.ColumnDefinitions.Count);
            Panel.SetZIndex(ed, 1000);
            grid.Children.Add(ed);
            ed.Focus();
        }
    }
}
