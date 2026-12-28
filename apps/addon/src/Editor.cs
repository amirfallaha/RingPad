// The page for one PC macro: record or add steps, choose the delay, the mouse movement and how it plays.
// Recording sees only what is pressed while this page is open and in front, and only between Record and
// Stop. Four keys (F9 to F12, can be changed) do it without the mouse.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Threading;

namespace RingPad {
    // Turns what happened (time in ms) into steps: short press = one step, mouse movement
    // = one step with its path.
    class Recorder {
        public const int Limit = 60000;
        readonly List<Step> steps = new List<Step>();
        readonly List<Step> held = new List<Step>();
        int end, kept;
        Step path;
        int pathStart, pathLast;
        public int Count { get { return steps.Count; } }
        static bool Same(Step a, string kind, int code) { return a.Kind == kind && a.Code == code; }

        Step Add(int t, Act act, string kind, int code) {
            ClosePath();
            var s = new Step {
                Wait = steps.Count == 0 ? 0 : Math.Max(0, t - end), Act = act, Kind = kind, Code = code
            };
            steps.Add(s);
            end = Math.Max(end, t);
            return s;
        }

        void ClosePath() {
            if (path == null) return;
            end = pathStart + path.Path.Count * Macro.Tick;
            path = null;
        }

        public void Down(int t, string kind, int code) {
            if (held.Any(h => Same(h, kind, code))) return;
            held.Add(Add(t, Act.Hold, kind, code));
        }

        public void Up(int t, string kind, int code) {
            var h = held.FirstOrDefault(x => Same(x, kind, code));
            if (h == null) return;
            held.Remove(h);
            if (path == null && steps[steps.Count - 1] == h) {
                h.Act = Act.Press;
                h.Hold = Math.Max(Macro.Tick, t - end);
                end = t;
            } else {
                Add(t, Act.Release, kind, code);
            }
        }

        public void Wheel(int t, int code) { Add(t, Act.Press, "wheel", code); }

        public void Move(int t, int dx, int dy) {
            if (dx == 0 && dy == 0) return;
            if (path != null && t - pathLast > 100)
                ClosePath();
            if (path == null) {
                path = Add(t, Act.Move, "move", 0);
                path.Path = new List<int[]>();
                pathStart = t;
            }
            int slot = Math.Max(0, t - pathStart) / Macro.Tick;
            while (path.Path.Count <= slot)
                path.Path.Add(new[] { 0, 0 });
            path.Path[slot][0] += dx;
            path.Path[slot][1] += dy;
            pathLast = t;
        }

        // Nothing stays held after a macro, or during a pause.
        public void LetGo(int t) {
            foreach (var h in held.ToList())
                Up(t, h.Kind, h.Code);
            ClosePath();
        }

        public List<Step> Finish(int t) {
            LetGo(t);
            return steps;
        }

        public void DropMoves() {  // the way of the mouse to our own buttons
            while (steps.Count > kept && steps[steps.Count - 1].Act == Act.Move)
                steps.RemoveAt(steps.Count - 1);
        }

        public void Keep() { kept = steps.Count; }  // what is there at a pause stays
    }

    class Editor : Grid {
        readonly Macro m;
        readonly string old;
        readonly Action close;
        readonly StackPanel list = new StackPanel();

        readonly TextBlock info = Ui.Text("", 14, Ui.Dim), wrong = Ui.Text("", 14, Ui.Orange),
            hint = Ui.Text("", 13, Ui.Dim);

        readonly ScrollViewer scroll;
        readonly Grid cover = new Grid { Visibility = Visibility.Hidden, Background = Ui.Back };
        readonly Border record, pause;
        readonly string before;
        readonly TextBox name;
        Border leave, clear;
        List<Step> gone;
        readonly Shortcuts cuts;
        Recorder rec;
        bool paused;
        Pads.Watch pads;
        readonly Stopwatch clock = new Stopwatch();
        HwndSource source;
        Window window, front;
        DispatcherTimer timer;
        const string Idle = "Records your keyboard, mouse and controller while this page is open.";

        public Editor(Macro edit, Action close) {
            this.close = close;
            old = edit == null ? null : edit.Name;
            m = edit
                ?? new Macro {
                    Name = Store.Macros().Contains("PC macro", StringComparer.OrdinalIgnoreCase)
                        ? Store.Free("PC macro")
                        : "PC macro"
                };
            before = m.Name + m.Save();
            Background = Ui.Back;
            Focusable = true;
            FocusVisualStyle = null;
            var back = new Grid {
                Width = 80,
                Height = 80,
                HorizontalAlignment = HorizontalAlignment.Left,
                VerticalAlignment = VerticalAlignment.Top,
                Background = Brushes.Transparent,
                Cursor = Cursors.Hand
            };
            try {
                back.Children.Add(new Image {
                    Width = 80,
                    Height = 80,
                    Source = new BitmapImage(
                        new Uri("pack://application:,,,/Resource/mainpage/Back_Enter.png")
                    )
                });
            } catch (Exception e) {
                Addon.Log(e);
            }
            var bt = Ui.Text("Back", 16, Ui.Grey);
            bt.HorizontalAlignment = HorizontalAlignment.Center;
            bt.Margin = new Thickness(0, 48, 0, 0);
            back.Children.Add(bt);
            back.MouseLeftButtonUp += delegate { Addon.Try(Leave); };

            var body = new Grid { MaxWidth = 1080, Margin = new Thickness(100, 36, 40, 28) };
            body.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(320) });
            body.ColumnDefinitions.Add(new ColumnDefinition());
            body.RowDefinitions.Add(new RowDefinition());
            body.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            var side = new StackPanel { Margin = new Thickness(0, 0, 40, 0) };
            side.Children.Add(Head("Name", 0));
            name = Ui.Box(m.Name, 280, s => {
                m.Name = s.Trim();
                wrong.Text = "";
            });
            name.HorizontalAlignment = HorizontalAlignment.Left;
            name.Height = 34;
            name.MaxLength = 32;
            side.Children.Add(name);
            side.Children.Add(Head("Record", 24));
            record = Ui.Button("●  Record", 280, delegate {
                if (rec == null)
                    StartRecord();
                else
                    End(true);
            });
            record.Height = 40;
            pause = Ui.Button("", 136, delegate {
                if (paused)
                    ContinueRecord();
                else
                    Pause(true);
            });
            pause.Height = 40;
            pause.Margin = new Thickness(8, 0, 0, 0);
            pause.Visibility = Visibility.Collapsed;
            var rr = new StackPanel { Orientation = Orientation.Horizontal };
            rr.Children.Add(record);
            rr.Children.Add(pause);
            side.Children.Add(rr);
            hint.TextWrapping = TextWrapping.Wrap;
            hint.Margin = new Thickness(0, 8, 0, 0);
            hint.MinHeight = 32;
            hint.Text = Idle;
            side.Children.Add(hint);
            side.Children.Add(Head("Delay", 22));
            var ms = Ui.Number(m.Fixed, 60, false, 60000, n => {
                m.Fixed = n;
                Draw();
            });
            var fixedRow = new StackPanel {
                Orientation = Orientation.Horizontal, Margin = new Thickness(0, 8, 0, 0)
            };
            fixedRow.Children.Add(ms);
            var u = Ui.Text("ms before every step", 13, Ui.Dim);
            u.VerticalAlignment = VerticalAlignment.Center;
            u.Margin = new Thickness(8, 0, 0, 0);
            fixedRow.Children.Add(u);
            string[] dn = { "recorded", "none", "fixed" };
            var ds = new Ui.Segment(new[] { "Recorded", "No delay", "Fixed" }, 89, i => {
                m.Delay = dn[i];
                fixedRow.Visibility = i == 2 ? Visibility.Visible : Visibility.Collapsed;
                Draw();
            });
            side.Children.Add(ds.View);
            side.Children.Add(fixedRow);
            side.Children.Add(Head("Mouse movement", 22));
            var mv = new Ui.Segment(new[] { "With", "Without" }, 89, i => {
                m.Move = i == 0;
                Draw();
            });
            side.Children.Add(mv.View);
            side.Children.Add(Head("When the button is pressed", 22));
            string[] pn = { "once", "held", "toggle" };
            var ps = new Ui.Segment(new[] { "Once", "While held", "On / off" }, 89, i => { m.Play = pn[i]; });
            side.Children.Add(ps.View);
            side.Children.Add(Head("Shortcuts", 22));
            side.Children.Add(cuts = new Shortcuts());
            body.Children.Add(side);

            var right = new Grid();
            right.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            right.RowDefinitions.Add(new RowDefinition());
            Grid.SetColumn(right, 1);
            Grid.SetRowSpan(right, 1);
            var top = new StackPanel {
                Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 12)
            };
            var st = Ui.Text("Steps", 18, Brushes.White);
            st.Width = 64;
            st.VerticalAlignment = VerticalAlignment.Center;
            top.Children.Add(st);
            Action<string, Action> add = (s, a) => {
                var b = Ui.Button(s, 96, a);
                b.Margin = new Thickness(6, 0, 0, 0);
                top.Children.Add(b);
            };
            add("+ Keyboard", delegate { Pick("Keyboard", p => Pickers.Keyboard(null, true, p), null); });
            add("+ Mouse", delegate {
                Pick(
                    "Mouse", p => Pickers.Mouse(null, p, (x, y, t) => { Insert(Step.Line(x, y, t)); }), null
                );
            });
            add("+ Controller", delegate { Pick("Controller", p => Pickers.Pad(p), null); });
            add("+ Wait", delegate { Insert(new Step { Act = Act.Wait, Kind = "wait", Wait = 100 }); });
            clear = Ui.Button("Clear all", 84, ClearAll);
            clear.HorizontalAlignment = HorizontalAlignment.Right;
            clear.VerticalAlignment = VerticalAlignment.Top;
            clear.ToolTip = "Takes all steps away. Nothing is saved before Save.";
            right.Children.Add(top);
            right.Children.Add(clear);
            scroll = new ScrollViewer {
                VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Content = list, Focusable = false
            };
            Grid.SetRow(scroll, 1);
            right.Children.Add(scroll);
            body.Children.Add(right);

            var foot = new Grid { Margin = new Thickness(0, 16, 0, 0) };
            Grid.SetRow(foot, 1);
            Grid.SetColumnSpan(foot, 2);
            info.VerticalAlignment = VerticalAlignment.Center;
            foot.Children.Add(info);
            foot.Children.Add(new StateLine(false) {
                HorizontalAlignment = HorizontalAlignment.Left,
                VerticalAlignment = VerticalAlignment.Center,
                Margin = new Thickness(180, 0, 0, 0)
            });
            var fr = new StackPanel {
                Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right
            };
            wrong.VerticalAlignment = VerticalAlignment.Center;
            wrong.Margin = new Thickness(0, 0, 16, 0);
            fr.Children.Add(wrong);
            leave = Ui.Button("Leave without saving", 170, delegate { close(); });
            leave.Visibility = Visibility.Collapsed;
            leave.Margin = new Thickness(0, 0, 8, 0);
            fr.Children.Add(leave);
            var save = Ui.Button("Save", 120, Save);
            Ui.Look(save, true);
            fr.Children.Add(save);
            foot.Children.Add(fr);
            body.Children.Add(foot);
            Children.Add(body);
            Children.Add(back);
            Children.Add(cover);
            ds.Select(Math.Max(0, Array.IndexOf(dn, m.Delay)));
            mv.Show(m.Move ? 0 : 1);
            ps.Show(Math.Max(0, Array.IndexOf(pn, m.Play)));
            Draw();

            // the window sees a key first, wherever the cursor is
            KeyEventHandler cut = (o, e) => {
                Addon.Try(delegate {
                    if (cover.Visibility != Visibility.Visible
                        && cuts.Take(Usb(e), e.IsRepeat, rec != null, Do))
                        e.Handled = true;
                });
            };
            Loaded += delegate {
                if (front == null && (front = Window.GetWindow(this)) != null)
                    front.PreviewKeyDown += cut;
            };
            Unloaded += delegate {
                if (front != null)
                    front.PreviewKeyDown -= cut;
                front = null;
            };
            PreviewKeyDown += (o, e) => {
                if (rec == null || paused) return;
                e.Handled = true;
                if (!e.IsRepeat) {
                    int c = Usb(e);
                    if (c != 0)
                        rec.Down(Now(), "key", c);
                }
            };
            // Print Screen only ever reports its release
            PreviewKeyUp += (o, e) => {
                if (rec == null || paused) return;
                e.Handled = true;
                int c = Usb(e);
                if (c == 0) return;
                if (c == 0x46)
                    rec.Down(Now(), "key", c);
                rec.Up(Now(), "key", c);
            };
            PreviewMouseDown += (o, e) => {
                int c = ButtonOf(e.ChangedButton);
                if (rec == null || paused || Ours()) return;
                e.Handled = true;
                if (c >= 0)
                    rec.Down(Now(), "mouse", c);
            };
            PreviewMouseUp += (o, e) => {
                int c = ButtonOf(e.ChangedButton);
                if (rec == null || paused || Ours() && rec.Count == 0) return;
                if (!Ours())
                    e.Handled = true;
                if (c >= 0)
                    rec.Up(Now(), "mouse", c);
            };
            PreviewMouseWheel += (o, e) => {
                if (rec == null || paused) return;
                e.Handled = true;
                rec.Wheel(Now(), e.Delta > 0 ? 0 : 1);
            };
            Unloaded += delegate {
                if (rec != null)
                    StopRecord();
            };
        }

        static TextBlock Head(string s, double top) {
            var t = Ui.Text(s, 14, Ui.Grey);
            t.Margin = new Thickness(0, top, 0, 8);
            return t;
        }

        static int ButtonOf(MouseButton b) {
            return b == MouseButton.Left ? 0 : b == MouseButton.Right ? 1 : b == MouseButton.Middle ? 2 : -1;
        }

        int Now() { return (int)clock.ElapsedMilliseconds; }
        bool Ours() { return record.IsMouseOver || pause.IsMouseOver; }

        // ---- steps ----
        void Insert(Step s) {
            m.Steps.Add(s);
            Draw();
            scroll.ScrollToEnd();
        }

        // All steps away with one click; the same button brings them back until there is a new step.
        void ClearAll() {
            if (rec != null) return;
            if (m.Steps.Count > 0) {
                gone = m.Steps.ToList();
                m.Steps.Clear();
            } else if (gone != null) {
                m.Steps.AddRange(gone);
                gone = null;
            }
            wrong.Text = "";
            Draw();
        }

        void Pick(string title, Func<Action<Assign>, FrameworkElement> make, Step change) {
            cover.Children.Clear();
            int act = 0;
            var v = new StackPanel {
                VerticalAlignment = VerticalAlignment.Center,
                HorizontalAlignment = HorizontalAlignment.Center,
                Margin = new Thickness(40)
            };
            var t = Ui.Text("Add a step: " + title, 20, Brushes.White);
            t.HorizontalAlignment = HorizontalAlignment.Center;
            t.Margin = new Thickness(0, 0, 0, 18);
            v.Children.Add(t);
            var how = new Ui.Segment(new[] { "Press", "Hold down", "Let go" }, 100, i => act = i);
            how.Show(0);
            how.View.HorizontalAlignment = HorizontalAlignment.Center;
            how.View.Margin = new Thickness(0, 0, 0, 24);
            v.Children.Add(how.View);
            v.Children.Add(
                make(a => {
                    Insert(new Step {
                        Act = a.Kind == "wheel" ? Act.Press : (Act)act,
                        Kind = a.Kind,
                        Code = a.Code,
                        Mods = a.Mods
                    });
                    Uncover();
                })
            );
            var no = Ui.Button("Cancel", 110, Uncover);
            no.HorizontalAlignment = HorizontalAlignment.Center;
            no.Margin = new Thickness(0, 28, 0, 0);
            v.Children.Add(no);
            cover.Children.Add(v);
            cover.Visibility = Visibility.Visible;
        }

        void Uncover() {
            cover.Visibility = Visibility.Hidden;
            cover.Children.Clear();
        }

        void Total() {
            int n = m.Used().Count(), t = m.Total();
            info.Text = n == 0
                ? "No steps yet"
                : n + (n == 1 ? " step" : " steps") + "   ·   " + (
                    t < 1000
                        ? t + " ms"
                        : (t / 1000.0).ToString(
                            "0.0", System.Globalization.CultureInfo.InvariantCulture
                        ) + " s"
                );
        }

        void Draw() {
            if (scroll == null) return;
            if (m.Steps.Count > 0)
                gone = null;
            ((TextBlock)clear.Child).Text = gone == null ? "Clear all" : "Undo";
            clear.Visibility = rec == null && (gone != null || m.Steps.Count > 0)
                ? Visibility.Visible
                : Visibility.Hidden;
            list.Children.Clear();
            bool first = true;
            int n = 0;
            if (m.Steps.Count == 0) {
                var e = Ui.Text("Press Record, or add steps with the buttons above.", 14, Ui.Dim);
                e.Margin = new Thickness(0, 24, 0, 0);
                list.Children.Add(e);
            }
            foreach (Step each in m.Steps) {
                Step s = each;
                bool used = m.Move || s.Act != Act.Move;
                int at = m.Steps.IndexOf(s);
                var r = new Grid { Height = 40, Background = Brushes.Transparent };
                foreach (double w in new[] { 34.0, 96, 0, 130, 112 })
                    r.ColumnDefinitions.Add(new ColumnDefinition {
                        Width = w == 0 ? new GridLength(1, GridUnitType.Star) : new GridLength(w)
                    });
                r.Children.Add(new Border {
                    Height = 1, Background = Ui.Line, VerticalAlignment = VerticalAlignment.Bottom
                });
                Grid.SetColumnSpan(r.Children[0], 5);
                Cell(r, 0, Ui.Text(used ? (++n).ToString() : "–", 13, Ui.Dim));
                Cell(
                    r,
                    1,
                    Ui.Text(
                        s.Act == Act.Hold
                            ? "Hold down"
                            : s.Act == Act.Release
                            ? "Let go"
                            : s.Act == Act.Press
                            ? "Press"
                            : "",
                        13,
                        Ui.Dim
                    )
                );
                var what = new StackPanel { Orientation = Orientation.Horizontal };
                var t = Ui.Text(
                    s.Text(),
                    14,
                    !used
                        ? Ui.Dim
                        : s.Act == Act.Hold || s.Act == Act.Release || s.Act == Act.Press || s.Act == Act.Move
                        ? Brushes.White
                        : Ui.Grey
                );
                if (!used)
                    t.TextDecorations = TextDecorations.Strikethrough;
                t.VerticalAlignment = VerticalAlignment.Center;
                what.Children.Add(t);
                if (s.Act == Act.Move)
                    what.Children.Add(Drawing(s.Path));
                if (s.Length > 30) {
                    var l = Ui.Text("for " + s.Length + " ms", 13, Ui.Dim);
                    l.Margin = new Thickness(12, 0, 0, 0);
                    l.VerticalAlignment = VerticalAlignment.Center;
                    what.Children.Add(l);
                }
                Cell(r, 2, what);
                if (used) {
                    var d = new StackPanel { Orientation = Orientation.Horizontal };
                    if (s.Act == Act.Wait || m.Delay == "recorded" && !first) {
                        if (s.Act != Act.Wait)
                            d.Children.Add(Small("after"));
                        d.Children.Add(
                            Ui.Number(s.Wait, 58, false, 60000, v => {
                                s.Wait = v;
                                Total();
                            })
                        );
                        d.Children.Add(Small("ms"));
                    } else if (!first) {
                        d.Children.Add(
                            Small(
                                "after "
                                    + (m.Delay == "fixed" ? Math.Max(Macro.Tick, m.Fixed) : Macro.Tick)
                                    + " ms"
                            )
                        );
                    }
                    d.HorizontalAlignment = HorizontalAlignment.Right;
                    Cell(r, 3, d);
                    first = false;
                }
                var k = new StackPanel {
                    Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right
                };
                k.Children.Add(
                    Tool("↑", "Move up", delegate {
                        if (at > 0) {
                            m.Steps.RemoveAt(at);
                            m.Steps.Insert(at - 1, s);
                            Draw();
                        }
                    })
                );
                k.Children.Add(
                    Tool("↓", "Move down", delegate {
                        if (at < m.Steps.Count - 1) {
                            m.Steps.RemoveAt(at);
                            m.Steps.Insert(at + 1, s);
                            Draw();
                        }
                    })
                );
                k.Children.Add(
                    Tool("×", "Remove", delegate {
                        m.Steps.RemoveAt(at);
                        Draw();
                    })
                );
                Cell(r, 4, k);
                list.Children.Add(r);
            }
            Total();
        }

        static void Cell(Grid r, int c, FrameworkElement e) {
            e.VerticalAlignment = VerticalAlignment.Center;
            Grid.SetColumn(e, c);
            r.Children.Add(e);
        }

        static TextBlock Small(string s) {
            var t = Ui.Text(s, 13, Ui.Dim);
            t.VerticalAlignment = VerticalAlignment.Center;
            t.Margin = new Thickness(6, 0, 6, 0);
            return t;
        }

        static Border Tool(string s, string tip, Action a) {
            var b = Ui.Button(s, 28, a);
            b.Height = 28;
            b.Background = Brushes.Transparent;
            b.MouseLeave += delegate { b.Background = Brushes.Transparent; };
            b.Margin = new Thickness(4, 0, 0, 0);
            b.ToolTip = tip;
            return b;
        }

        static FrameworkElement Drawing(List<int[]> p) {
            var l = new Polyline {
                Stroke = Ui.Blue, StrokeThickness = 1.5, StrokeLineJoin = PenLineJoin.Round
            };
            double x = 0, y = 0;
            var pts = new List<Point> { new Point(0, 0) };
            foreach (var q in p) {
                x += q[0];
                y += q[1];
                pts.Add(new Point(x, y));
            }
            double x0 = pts.Min(a => a.X), y0 = pts.Min(a => a.Y),
                k = Math.Min(
                    56 / Math.Max(1, pts.Max(a => a.X) - x0), 24 / Math.Max(1, pts.Max(a => a.Y) - y0)
                );
            foreach (var a in pts)
                l.Points.Add(new Point((a.X - x0) * k + 2, (a.Y - y0) * k + 2));
            return new Border {
                Child = l, Width = 62, Height = 30, Margin = new Thickness(12, 0, 0, 0),
                Background = Ui.Panel, CornerRadius = new CornerRadius(3)
            };
        }

        // ---- recording ----
        public void StartRecord() {
            if (rec != null) return;
            var mine = rec = new Recorder();
            paused = false;
            clock.Restart();
            record.Width = 136;
            Label(record, "■  Stop");
            record.Background = Ui.Orange;
            pause.Visibility = Visibility.Visible;
            Label(pause, "❚❚  Pause");
            clear.Visibility = Visibility.Hidden;
            list.IsEnabled = cuts.IsEnabled = false;
            Focus();
            Keyboard.Focus(this);
            pads = new Pads.Watch(
                Now,
                (t, b, down) => Dispatcher.BeginInvoke(
                    DispatcherPriority.Send,
                    new Action(delegate {
                        Addon.Try(delegate {
                            if (rec != mine || paused) return;
                            if (down)
                                rec.Down(t, "pad", b);
                            else
                                rec.Up(t, "pad", b);
                        });
                    })
                )
            );
            window = Window.GetWindow(this);
            if (window != null)
                window.Deactivated += Gone;
            source = PresentationSource.FromVisual(this) as HwndSource;
            if (source != null) {
                source.AddHook(Raw);
                Listen(0, source.Handle);
            }
            timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(200) };
            timer.Tick += delegate {
                if (Now() > Recorder.Limit)
                    Addon.Try(StopRecord);
                else
                    Tell();
            };
            timer.Start();
            Tell();
        }

        static void Label(Border b, string s) {
            Ui.Look(b, true);
            ((TextBlock)b.Child).Text = s;
        }

        void Tell() {
            info.Text = (paused ? "Paused   " : "Recording   ")
                + (Now() / 1000.0).ToString("0.0", System.Globalization.CultureInfo.InvariantCulture)
                + " s";
            hint.Text = paused
                ? "Paused. Nothing is recorded now."
                : "Recording… use your keyboard, mouse and controller." + (
                    pads.Looked && !pads.Seen ? " (No controller found.)" : ""
                );
        }

        public void PauseRecord() { Pause(false); }

        void Pause(bool click) {
            if (rec == null || paused) return;
            rec.LetGo(Now());
            if (click)
                rec.DropMoves();
            rec.Keep();
            clock.Stop();
            paused = true;
            Label(pause, "●  Continue");
            Tell();
        }

        public void ContinueRecord() {
            if (rec == null || !paused) return;
            paused = false;
            clock.Start();
            Label(pause, "❚❚  Pause");
            Focus();
            Keyboard.Focus(this);
            Tell();
        }

        // The four shortcuts; one that has no meaning at the moment does nothing (and is never recorded).
        void Do(int cut) {
            if (cut == 0 && rec == null)
                StartRecord();
            else if (cut == 1)
                PauseRecord();
            else if (cut == 2)
                ContinueRecord();
            else if (cut == 3 && rec != null)
                StopRecord();
        }

        void Gone(object o, EventArgs e) {
            Addon.Try(delegate {
                if (rec != null && !paused)
                    StopRecord();
            });
        }

        public void StopRecord() { End(false); }

        void End(bool click) {
            var got = rec.Finish(Now());
            if (click && !paused)
                rec.DropMoves();
            rec = null;
            paused = false;
            pads.Dispose();
            pads = null;
            timer.Stop();
            if (window != null)
                window.Deactivated -= Gone;
            if (source != null) {
                source.RemoveHook(Raw);
                Listen(1, IntPtr.Zero);
                source = null;
            }
            record.Width = 280;
            Label(record, "●  Record");
            Ui.Look(record, false);
            pause.Visibility = Visibility.Collapsed;
            hint.Text = Idle;
            list.IsEnabled = cuts.IsEnabled = true;
            if (got.Count > 0 && m.Steps.Count > 0)
                got[0].Wait = 100;
            m.Steps.AddRange(got);
            Draw();
            scroll.ScrollToEnd();
        }

        public void Feed(Action<Recorder> a) { a(rec); }

        // Windows key -> USB code. Num Enter and Enter share one Windows key, told apart by "extended".
        static int Usb(KeyEventArgs e) {
            Key k = e.Key == Key.System
                ? e.SystemKey
                : e.Key == Key.ImeProcessed
                ? e.ImeProcessedKey
                : e.Key == Key.DeadCharProcessed
                ? e.DeadCharProcessedKey
                : e.Key;
            int v = KeyInterop.VirtualKeyFromKey(k);
            bool ext = false;
            try {
                var p = typeof(KeyEventArgs).GetProperty(
                    "IsExtendedKey",
                    System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic
                );
                ext = p != null && (bool)p.GetValue(e, null);
            } catch { }
            return FromVk(v, ext);
        }

        public static int FromVk(int v, bool ext) {
            if (v >= 'A' && v <= 'Z') return v - 'A' + 4;
            if (v >= '1' && v <= '9') return v - '1' + 0x1E;
            if (v == '0') return 0x27;
            if (v >= 0x61 && v <= 0x69) return v - 0x61 + 0x59;
            if (v >= 0x70 && v <= 0x7B) return v - 0x70 + 0x3A;
            if (v == 0x0D) return ext ? 0x58 : 0x28;
            int c;
            return vk.TryGetValue(v, out c) ? c : 0;
        }

        static readonly Dictionary<int, int> vk = new Dictionary<int, int> {
            { 0x08, 0x2A }, { 0x09, 0x2B }, { 0x13, 0x48 }, { 0x14, 0x39 }, { 0x1B, 0x29 }, { 0x20, 0x2C },
            { 0x21, 0x4B }, { 0x22, 0x4E }, { 0x23, 0x4D }, { 0x24, 0x4A }, { 0x25, 0x50 }, { 0x26, 0x52 },
            { 0x27, 0x4F }, { 0x28, 0x51 }, { 0x2C, 0x46 }, { 0x2D, 0x49 }, { 0x2E, 0x4C }, { 0x5B, 0xE3 },
            { 0x5C, 0xE7 }, { 0x5D, 0x65 }, { 0x60, 0x62 }, { 0x6A, 0x55 }, { 0x6B, 0x57 }, { 0x6D, 0x56 },
            { 0x6E, 0x63 }, { 0x6F, 0x54 }, { 0x90, 0x53 }, { 0x91, 0x47 }, { 0xA0, 0xE1 }, { 0xA1, 0xE5 },
            { 0xA2, 0xE0 }, { 0xA3, 0xE4 }, { 0xA4, 0xE2 }, { 0xA5, 0xE6 }, { 0xBA, 0x33 }, { 0xBB, 0x2E },
            { 0xBC, 0x36 }, { 0xBD, 0x2D }, { 0xBE, 0x37 }, { 0xBF, 0x38 }, { 0xC0, 0x35 }, { 0xDB, 0x2F },
            { 0xDC, 0x31 }, { 0xDD, 0x30 }, { 0xDE, 0x34 }, { 0xE2, 0x64 }
        };

        // The mouse's own counts (not pixels), so that the controller can repeat the same movement.
        [StructLayout(LayoutKind.Sequential)]
        struct Device {
            public ushort Page, Usage;
            public int Flags;
            public IntPtr Window;
        }

        [DllImport("user32.dll", SetLastError = true)]
        static extern bool RegisterRawInputDevices(Device[] d, int n, int size);
        [DllImport("user32.dll")]
        static extern int GetRawInputData(IntPtr h, int what, byte[] data, ref int size, int header);

        static void Listen(int flags, IntPtr w) {
            var d = new[] { new Device { Page = 1, Usage = 2, Flags = flags, Window = w } };
            if (!RegisterRawInputDevices(d, 1, Marshal.SizeOf(typeof(Device))))
                Addon.Log(
                    new Exception("mouse movement cannot be read, code " + Marshal.GetLastWin32Error())
                );
        }

        IntPtr Raw(IntPtr w, int msg, IntPtr wp, IntPtr lp, ref bool handled) {
            if (msg != 0xFF || rec == null || paused) return IntPtr.Zero;
            Addon.Try(delegate {
                int head = 8 + 2 * IntPtr.Size, size = 128;
                var b = new byte[size];
                int n = GetRawInputData(lp, 0x10000003, b, ref size, head);
                if (n < head + 20 || BitConverter.ToInt32(b, 0) != 0 || (b[head] & 1) != 0) return;
                rec.Move(Now(), BitConverter.ToInt32(b, head + 12), BitConverter.ToInt32(b, head + 16));
            });
            return IntPtr.Zero;
        }

        // ---- leaving ----
        public void Save() {
            if (rec != null)
                StopRecord();
            m.Name = name.Text.Trim();
            string w = Store.Wrong(m.Name, old);
            if (w == "" && m.Steps.Count == 0)
                w = "Add at least one step";
            if (w != "") {
                wrong.Text = w;
                return;
            }
            Store.Save(m, old);
            close();
        }

        void Leave() {
            if (rec != null) {
                StopRecord();
                return;
            }
            if (cover.Visibility == Visibility.Visible) {
                Uncover();
                return;
            }
            if (m.Name + m.Save() == before || leave.Visibility == Visibility.Visible) {
                close();
                return;
            }
            wrong.Text = "Not saved yet";
            leave.Visibility = Visibility.Visible;
        }
    }

    // The keys that start, pause, continue and stop a recording. A click on one, then
    // another key, changes it. They are never recorded themselves.
    class Shortcuts : Grid {
        static readonly string[] what = { "Record", "Pause", "Continue", "Stop" };
        static int[] keys;
        readonly Border[] show = new Border[4];
        int waiting = -1;
        static string File { get { return System.IO.Path.Combine(Store.Dir, "shortcuts.txt"); } }

        public static int[] Read() {
            var k = new[] { 0x42, 0x43, 0x44, 0x45 };  // F9 to F12
            try {
                if (System.IO.File.Exists(File)) {
                    var n = System.IO.File.ReadAllText(File).Split(
                        new[] { ' ', '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries
                    ).Select(int.Parse).ToArray();
                    if (n.Length == 4 && n.Distinct().Count() == 4 && n.All(Good)) return n;
                }
            } catch (Exception e) {
                Addon.Log(e);
            }
            return k;
        }

        // Ctrl, Shift, Alt and Win are for keys pressed together
        static bool Good(int c) { return c >= 4 && c < 0xE0; }

        public Shortcuts() {
            if (keys == null)
                keys = Read();
            HorizontalAlignment = HorizontalAlignment.Left;
            Width = 280;
            foreach (double w in new[] { 62.0, 74, 70, 74 })
                ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(w) });
            RowDefinitions.Add(new RowDefinition());
            RowDefinitions.Add(new RowDefinition());
            for (int i = 0; i < 4; i++) {
                int n = i;
                var t = Ui.Text(what[i], 13, Ui.Dim);
                t.VerticalAlignment = VerticalAlignment.Center;
                t.Margin = new Thickness(i % 2 * 12, 0, 0, 6);
                SetRow(t, i / 2);
                SetColumn(t, i % 2 * 2);
                Children.Add(t);
                var b = show[i] = Ui.Button("", 74, delegate {
                    waiting = waiting == n ? -1 : n;
                    Draw();
                });
                b.Height = 28;
                b.Margin = new Thickness(0, 0, 0, 6);
                b.ToolTip = "Click, then press another key";
                SetRow(b, i / 2);
                SetColumn(b, i % 2 * 2 + 1);
                Children.Add(b);
            }
            Draw();
        }

        void Draw() {
            for (int i = 0; i < 4; i++) {
                Ui.Look(show[i], waiting == i);
                ((TextBlock)show[i].Child).Text = waiting == i ? "Press…" : Names.Of("key", keys[i]);
            }
        }

        // A key was pressed on the page. true = it is one of ours (or the new one for a
        // shortcut), and nobody else gets it.
        public bool Take(int c, bool again, bool recording, Action<int> act) {
            if (waiting >= 0 && !recording) {
                if (again || c == 0 || c >= 0xE0) return true;
                int n = waiting, other = Array.IndexOf(keys, c);
                waiting = -1;
                // Esc: leave it as it is; a key that is used already: the two change places
                if (c != 0x29 && Good(c)) {
                    if (other >= 0)
                        keys[other] = keys[n];
                    keys[n] = c;
                    System.IO.Directory.CreateDirectory(Store.Dir);
                    System.IO.File.WriteAllText(File, string.Join(" ", keys));
                }
                Draw();
                return true;
            }
            int i = Array.IndexOf(keys, c);  // writing a name or a number
            if (i < 0) return false;
            bool f = c >= 0x3A && c <= 0x45;
            if (!recording && !f && Keyboard.FocusedElement is TextBox) return false;
            if (!again)
                act(i);
            return true;
        }
    }
}
