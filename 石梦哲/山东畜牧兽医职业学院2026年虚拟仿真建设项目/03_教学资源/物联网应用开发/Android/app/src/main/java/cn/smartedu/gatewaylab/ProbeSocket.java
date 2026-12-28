package cn.smartedu.gatewaylab;

import org.json.JSONObject;

import org.json.JSONException;
import java.io.InputStream;
import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.Locale;

/** One authorized simulation request over an ADB forwarded loopback socket. */
final class ProbeSocket {
    static final int PORT = 18968;
    final String code = String.format(Locale.ROOT, "%06d", new SecureRandom().nextInt(1000000));
    private volatile ServerSocket listener;
    private volatile Socket peer;
    private volatile boolean cancelled;

    interface Request {
        JSONObject run(int value) throws IOException, JSONException;
    }

    private String readCommand(InputStream input) throws IOException {
        StringBuilder line = new StringBuilder();
        while (line.length() < 20) {
            int next = input.read();
            if (next == '\n') return line.toString();
            if (next < 32 || next > 126) break;
            line.append((char) next);
        }
        return "";
    }

    void share(JSONObject snapshot, Request request, Runnable ready) throws IOException, JSONException {
        try (ServerSocket server = new ServerSocket(PORT, 1, InetAddress.getByName("127.0.0.1"))) {
            listener = server;
            if (cancelled) return;
            server.setSoTimeout(45000);
            ready.run();
            try (Socket socket = server.accept()) {
                peer = socket;
                if (cancelled) return;
                socket.setSoTimeout(3000);
                String command = readCommand(socket.getInputStream());
                if (cancelled) return;
                JSONObject response = snapshot;
                String prefix = "APPLY " + code + " ";
                if (request != null && command.startsWith(prefix)
                        && command.substring(prefix.length()).matches("0|[1-9][0-9]?|100")) {
                    response = request.run(Integer.parseInt(command.substring(prefix.length())));
                } else if (!command.equals("READ " + code)) {
                    socket.getOutputStream().write("DENIED\n".getBytes(StandardCharsets.US_ASCII));
                    throw new IOException("口令、输入或共享权限不符，本次连接已关闭。");
                }
                if (cancelled) return;
                socket.getOutputStream().write((response.toString() + "\n").getBytes(StandardCharsets.UTF_8));
            }
        } catch (SocketTimeoutException timeout) {
            throw new IOException("等待上位机超时，已关闭共享。");
        } finally {
            listener = null;
            peer = null;
        }
    }

    void stop() {
        cancelled = true;
        Socket connection = peer;
        ServerSocket server = listener;
        try {
            if (connection != null) connection.close();
        } catch (IOException ignored) {
            // The worker also closes the socket when its blocking read ends.
        }
        try {
            if (server != null) server.close();
        } catch (IOException ignored) {
            // A concurrent timeout may have closed the listener already.
        }
    }
}
