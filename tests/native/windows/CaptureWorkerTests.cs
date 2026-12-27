// Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;

namespace ComputerUse.Windows
{
    // The picture helper is started before the first picture is asked for.
    internal static class CaptureWorkerTests
    {
        internal static void Run()
        {
            var slow = new Helper { StartMs = 300 };
            using (var worker = new NativeCaptureWorker(() => slow))
            {
                worker.Prepare();
                Require(slow.Asked.Wait(5000), "the helper is told to get ready without a picture being asked for");
                Require(slow.Routes[0] == "prepare", "getting ready names no window");
                Require((string)Picture(worker, 1500)["png"] == "picture",
                        "the first picture consumes the matching preparation reply before taking a picture");
                Require(slow.Routes.Count == 2 && !slow.Stopped, "the prepared helper is the one that takes the picture");
            }

            var made = new Queue<Helper>(new[] { new Helper { Broken = true }, new Helper() });
            var broken = made.Peek();
            using (var worker = new NativeCaptureWorker(() => made.Dequeue()))
            {
                worker.Prepare();
                Require(broken.Asked.Wait(5000), "the first helper is asked to get ready");
                bool failed = false;
                try { Picture(worker, 100); }
                catch (IOException) { failed = true; }
                Require(failed && broken.Stopped, "a helper that ends while getting ready is given up");
                Require((string)Picture(worker, 100)["png"] == "picture", "the next picture starts another helper");
            }

            var late = new Helper { StartMs = 5000 };
            using (var worker = new NativeCaptureWorker(() => late))
            {
                worker.Prepare();
                Require(late.Asked.Wait(5000), "worker started");
                bool expired = false;
                try { Picture(worker, 30); }
                catch (Failure) { expired = true; }
                Require(expired && late.Stopped && late.Routes.Count == 1, "preparation respects the picture budget");
            }

            var wrong = new Helper { Mismatch = true };
            using (var worker = new NativeCaptureWorker(() => wrong))
            {
                worker.Prepare();
                Require(wrong.Asked.Wait(5000), "worker started");
                bool rejected = false;
                try { Picture(worker, 1000); }
                catch (Failure) { rejected = true; }
                Require(rejected && wrong.Stopped && wrong.Routes.Count == 1, "wrong preparation id stops capture");
            }

            var plain = new Helper();
            using (var worker = new NativeCaptureWorker(() => plain))
                Require((string)Picture(worker, 100)["png"] == "picture" && plain.Routes[0] == "wgc",
                        "a picture without preparation starts the helper itself");
        }

        static Dictionary<string, object> Picture(NativeCaptureWorker worker, int budgetMs)
        {
            return worker.Exchange(Wire.Obj("route", "wgc"), new Request(CancellationToken.None, 5000), budgetMs);
        }

        sealed class Helper : INativeWorkerProcess
        {
            internal int StartMs;
            internal bool Broken, Stopped, Mismatch;
            internal readonly List<string> Routes = new List<string>();
            internal readonly ManualResetEventSlim Asked = new ManualResetEventSlim();
            readonly Queue<string> replies = new Queue<string>();
            double ready;
            public bool ExitConfirmed { get { return Stopped; } }
            public void Send(object value)
            {
                var message = Wire.Object(value);
                string route = Wire.Str(message, "route");
                if (Routes.Count == 0)
                    ready = Wire.Now + StartMs;
                Routes.Add(route);
                replies.Enqueue(route == "prepare" ? "{\"id\":" + (Mismatch ? (object)999 : message["id"]) + ",\"ready\":true}"
                                                   : "{\"id\":" + message["id"] + ",\"png\":\"picture\"}");
                Asked.Set();
            }
            public string Poll(int milliseconds)
            {
                if (Broken)
                    throw new IOException("ended");
                if (Wire.Now < ready)
                {
                    Thread.Sleep(Math.Min(milliseconds, 10));
                    return null;
                }
                return replies.Dequeue();
            }
            public bool Stop(int grace = 0) { return Stopped = true; }
            public void Dispose() {}
        }

        static void Require(bool condition, string message)
        {
            if (!condition)
                throw new InvalidOperationException(message);
        }
    }
}
