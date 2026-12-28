import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.Executors;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.locks.ReentrantReadWriteLock;

/** Classroom examples for thread coordination and simulated sensor readback. */
public final class ConcurrentSampling {
    record Reading(String sensor, int temperature) {}

    static final class ReadingBook {
        private final ReentrantReadWriteLock lock = new ReentrantReadWriteLock();
        private final List<Reading> saved = new ArrayList<>();

        void add(Reading sample) {
            lock.writeLock().lock();
            try {
                saved.add(sample);
            } finally {
                lock.writeLock().unlock();
            }
        }

        List<Reading> snapshot() {
            lock.readLock().lock();
            try {
                return List.copyOf(saved);
            } finally {
                lock.readLock().unlock();
            }
        }
    }

    static List<Reading> readWithBackPressure() throws Exception {
        var queue = new ArrayBlockingQueue<Reading>(1);
        var slots = new Semaphore(1);
        var start = new CyclicBarrier(2);
        var book = new ReadingBook();
        var pool = Executors.newFixedThreadPool(2);
        try {
            var producer = pool.submit(() -> {
                start.await(2, TimeUnit.SECONDS);
                for (var reading : List.of(new Reading("A", 22), new Reading("B", 26), new Reading("C", 28))) {
                    if (!slots.tryAcquire(1, TimeUnit.SECONDS))
                        throw new TimeoutException("下游来不及处理采样");
                    if (!queue.offer(reading, 1, TimeUnit.SECONDS)) {
                        slots.release();
                        throw new TimeoutException("采样队列已满");
                    }
                }
                return 3;
            });
            var consumer = pool.submit(() -> {
                start.await(2, TimeUnit.SECONDS);
                for (int index = 0; index < 3; index++) {
                    var reading = queue.poll(1, TimeUnit.SECONDS);
                    if (reading == null) throw new TimeoutException("没有收到采样");
                    try {
                        book.add(reading);
                    } finally {
                        slots.release();
                    }
                }
                return book.snapshot();
            });
            int expected = producer.get(6, TimeUnit.SECONDS);
            var rows = consumer.get(6, TimeUnit.SECONDS);
            if (rows.size() != expected) throw new IllegalStateException("采集数量不一致");
            return rows;
        } finally {
            pool.shutdownNow();
        }
    }

    static boolean missingSensor() throws InterruptedException {
        var queue = new ArrayBlockingQueue<Reading>(1);
        return queue.poll(Duration.ofMillis(60).toMillis(), TimeUnit.MILLISECONDS) == null;
    }

    static int scheduledReading() throws Exception {
        var scheduler = Executors.newSingleThreadScheduledExecutor();
        try {
            var request = scheduler.schedule(() -> 29, 75, TimeUnit.MILLISECONDS);
            return request.get(1, TimeUnit.SECONDS);
        } finally {
            scheduler.shutdownNow();
        }
    }

    static void showWorksheet() {
        var frame = new javax.swing.JFrame("并发采样实训");
        var content = new javax.swing.JPanel(new java.awt.BorderLayout(8, 8));
        content.setBorder(javax.swing.BorderFactory.createEmptyBorder(16, 16, 16, 16));
        var run = new javax.swing.JButton("开始模拟采样");
        var report = new javax.swing.JTextArea("练习目标：观察有界队列的采样顺序与回读结果。", 9, 40);
        report.setEditable(false);
        report.setLineWrap(true);
        content.add(new javax.swing.JScrollPane(report), java.awt.BorderLayout.CENTER);
        content.add(run, java.awt.BorderLayout.SOUTH);
        run.addActionListener(event -> {
            run.setEnabled(false);
            report.setText("正在采样…");
            new javax.swing.SwingWorker<List<Reading>, Void>() {
                protected List<Reading> doInBackground() throws Exception {
                    return readWithBackPressure();
                }
                protected void done() {
                    try {
                        var lines = get().stream().map(row -> "采样通道 " + row.sensor() + " · " + row.temperature() + " °C").toList();
                        report.setText("课堂模拟回读\n" + String.join("\n", lines));
                    } catch (Exception error) {
                        report.setText("采样中断，请重新开始。");
                    } finally {
                        run.setEnabled(true);
                    }
                }
            }.execute();
        });
        frame.setContentPane(content);
        frame.pack();
        frame.setDefaultCloseOperation(javax.swing.WindowConstants.DISPOSE_ON_CLOSE);
        frame.setLocationByPlatform(true);
        frame.setVisible(true);
    }


    static final class Counter {
        private int value;
        synchronized int next() { return ++value; }
    }

    static void threadLab() throws Exception {
        Counter counter = new Counter();
        var done = new java.util.concurrent.CountDownLatch(1);
        var monitor = new Object();
        var readings = new java.util.concurrent.LinkedBlockingDeque<Integer>(2);
        Thread worker = new Thread(() -> {
            synchronized (monitor) {
                readings.push(counter.next());
                Thread.yield();
                readings.push(counter.next());
                monitor.notifyAll();
            }
            try {
                Thread.sleep(10);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            } finally {
                done.countDown();
            }
        }, "temperature");
        worker.setDaemon(true);
        worker.setPriority(Thread.NORM_PRIORITY);
        System.out.println(worker.getState());
        synchronized (monitor) {
            worker.start();
            long until = System.nanoTime() + TimeUnit.SECONDS.toNanos(2);
            while (readings.size() < 2) {
                long remaining = until - System.nanoTime();
                if (remaining <= 0) throw new TimeoutException("等待采样失败");
                TimeUnit.NANOSECONDS.timedWait(monitor, remaining);
            }
            System.out.println("后进先出 " + readings.pollFirst(1, TimeUnit.SECONDS)
                    + " " + readings.pollFirst(1, TimeUnit.SECONDS));
        }
        if (!done.await(2, TimeUnit.SECONDS)) throw new TimeoutException("线程未完成");
        worker.join(1000);
        System.out.println(worker.getState());
        Thread probe = new Thread(() -> System.out.println("运行线程 " + Thread.currentThread().getName()), "sensor-2");
        probe.run();
        probe.start();
        probe.join(1000);
    }

    static void pools() throws Exception {
        var single = Executors.newSingleThreadExecutor();
        var cached = Executors.newCachedThreadPool();
        var custom = new java.util.concurrent.ThreadPoolExecutor(1, 2, 1, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(2), new java.util.concurrent.ThreadPoolExecutor.AbortPolicy());
        try {
            for (var executor : List.of(single, cached, custom)) {
                var result = executor.submit(() -> new Reading(Thread.currentThread().getName(), 25));
                System.out.println(result.get(2, TimeUnit.SECONDS));
            }
        } finally {
            single.shutdownNow();
            cached.shutdownNow();
            custom.shutdownNow();
        }
    }

    // Both workers hold one lock. Timed acquisition prevents an indefinite deadlock.
    static boolean pair(java.util.concurrent.locks.ReentrantLock first,
                        java.util.concurrent.locks.ReentrantLock second, CyclicBarrier ready) throws Exception {
        first.lockInterruptibly();
        try {
            ready.await(2, TimeUnit.SECONDS);
            if (!second.tryLock(100, TimeUnit.MILLISECONDS)) return false;
            try {
                return true;
            } finally {
                second.unlock();
            }
        } finally {
            first.unlock();
        }
    }

    static void lockOrder() throws Exception {
        var a = new java.util.concurrent.locks.ReentrantLock();
        var b = new java.util.concurrent.locks.ReentrantLock();
        var ready = new CyclicBarrier(2);
        var pool = Executors.newFixedThreadPool(2);
        try {
            var forward = pool.submit(() -> pair(a, b, ready));
            var reverse = pool.submit(() -> pair(b, a, ready));
            boolean first = forward.get(3, TimeUnit.SECONDS);
            boolean second = reverse.get(3, TimeUnit.SECONDS);
            if (first && second || a.isLocked() || b.isLocked())
                throw new IllegalStateException("未正确处理循环等待");
            System.out.println("A→B " + first + "，B→A " + second + "，超时回退后两把锁均已释放");
        } finally {
            pool.shutdownNow();
        }
    }

    public static void main(String[] args) throws Exception {
        if (args.length == 1) {
            switch (args[0]) {
                case "--threads" -> { threadLab(); return; }
                case "--pools" -> { pools(); return; }
                case "--lock-order" -> { lockOrder(); return; }
            }
        }
        if (args.length == 1 && "--gui".equals(args[0])) {
            javax.swing.SwingUtilities.invokeLater(ConcurrentSampling::showWorksheet);
            return;
        }
        var rows = readWithBackPressure();
        if (!rows.equals(List.of(new Reading("A", 22), new Reading("B", 26), new Reading("C", 28))))
            throw new IllegalStateException("读数或采样顺序不一致");
        if (!missingSensor()) throw new IllegalStateException("未触发空队列超时");
        if (scheduledReading() != 29) throw new IllegalStateException("未读取调度采样");
        System.out.println("boundedQueue=22,26,28; timeout=observed; scheduled=29");
    }
}
