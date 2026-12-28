// The controller's buttons as Windows sees them, for recording a macro. Only reads, and
// only between Record and Stop.
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Threading;

namespace RingPad {
    static class Pads {
        const int Places = 4;  // Windows has four places for controllers

        // Windows' order of the buttons -> the order of Names.Buttons: A B X Y LB RB LT RT L3 R3 View Menu
        // Home Up Down Left Right (the triggers have no bit of their own)
        static readonly int[] bits = {
            0x1000, 0x2000, 0x4000, 0x8000, 0x100, 0x200, 0, 0, 0x40, 0x80, 0x20, 0x10, 0x400, 1, 2, 4, 8
        };

        // The door to the outside: place -> what is pressed, -1 = no controller there.
        // Tests put their own here. ("was": a trigger counts from a quarter of the way, and
        // is let go a little earlier, as in the controller)
        public static Func<int, int, int> Read = delegate(int place, int was) {
            var s = new byte[32];
            return Ask(place, s) != 0 ? -1 : Order(BitConverter.ToUInt16(s, 4), s[6], s[7], was);
        };

        public static int Order(int b, int left, int right, int was) {
            int r = 0;
            for (int i = 0; i < bits.Length; i++)
                if ((b & bits[i]) != 0)
                    r |= 1 << i;
            if (left >= ((was & 1 << 6) != 0 ? 40 : 60))
                r |= 1 << 6;
            if (right >= ((was & 1 << 7) != 0 ? 40 : 60))
                r |= 1 << 7;
            return r;
        }

        static int Ask(int place, byte[] s) {  // the whole answer has the Home button too
            try { return Whole(place, s); } catch (EntryPointNotFoundException) { return Plain(place, s); }
        }

        // Tells every change (time, button, pressed) from a thread of its own, until
        // Dispose. What is pressed already at the start is not a change.
        public sealed class Watch : IDisposable {
            volatile bool on = true;
            volatile int there = -1;
            readonly Func<int> now;
            readonly Action<int, int, bool> say;
            readonly Thread t;
            public bool Seen { get { return there > 0; } }
            public bool Looked { get { return there >= 0; } }

            public Watch(Func<int> now, Action<int, int, bool> say) {
                this.now = now;
                this.say = say;
                t = new Thread(Work) {
                    IsBackground = true, Name = "RingPad recording", Priority = ThreadPriority.AboveNormal
                };
                t.Start();
            }

            public void Dispose() {
                on = false;
                if (Thread.CurrentThread != t)
                    t.Join(500);
            }

            void Work() {
                var was = new int[Places];
                for (int i = 0; i < Places; i++)
                    was[i] = -1;
                var look = Stopwatch.StartNew();
                long next = 0;
                Period(1);
                try {
                    while (on) {
                        // asking for a place without a controller is slow: only once a second
                        bool all = look.ElapsedMilliseconds >= next;
                        if (all)
                            next = look.ElapsedMilliseconds + 1000;
                        int n = 0;
                        for (int p = 0; p < Places && on; p++) {
                            if (was[p] < 0 && !all) continue;  // a controller that is gone let everything go
                            int b = Read(p, Math.Max(0, was[p])), t = now(),
                                change = was[p] < 0 ? 0 : Math.Max(0, b) ^ was[p];
                            if (b >= 0)
                                n++;
                            was[p] = b;
                            for (int i = 0; change != 0; i++, change >>= 1)
                                if ((change & 1) != 0)
                                    say(t, i, b > 0 && (b >> i & 1) != 0);
                        }
                        there = n;
                        Thread.Sleep(1);
                    }
                } catch (Exception e) {
                    there = 0;
                    Addon.Log(e);
                } finally {
                    PeriodEnd(1);
                }
            }
        }

        [DllImport("xinput1_4.dll", EntryPoint = "#100")]
        static extern int Whole(int place, [In, Out] byte[] state);
        [DllImport("xinput1_4.dll", EntryPoint = "XInputGetState")]
        static extern int Plain(int place, [In, Out] byte[] state);
        [DllImport("winmm.dll", EntryPoint = "timeBeginPeriod")]
        static extern int Period(int ms);
        [DllImport("winmm.dll", EntryPoint = "timeEndPeriod")]
        static extern int PeriodEnd(int ms);
    }
}
