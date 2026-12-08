"""A small client for the Chrome DevTools Protocol, using only Python's standard
library, so the tests need nothing installed but Python 3 and Docker.

It drives the one tab of the headless Chrome that ../test.sh starts.
"""
import base64
import json
import os
import socket
import struct
import time
import urllib.request


class Browser:
    def __init__(self, port):
        tabs = None
        for _ in range(100):   # Chrome may still be starting
            try:
                tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json'))
                break
            except OSError:
                time.sleep(0.1)
        if tabs is None:
            raise RuntimeError(f'no Chrome on port {port}')
        url = next(t for t in tabs if t['type'] == 'page')['webSocketDebuggerUrl']
        self._connect(url)
        self.id = 0
        self.events = []
        for domain in ('Page', 'Runtime', 'Log'):
            self.call(domain + '.enable')

    # --- the WebSocket the protocol runs over
    def _connect(self, url):
        hostport, path = url[len('ws://'):].split('/', 1)
        host, port = hostport.split(':')
        self.sock = socket.create_connection((host, int(port)))
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f'GET /{path} HTTP/1.1\r\nHost: {hostport}\r\n'
                           'Upgrade: websocket\r\nConnection: Upgrade\r\n'
                           f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        reply = b''
        while b'\r\n\r\n' not in reply:
            reply += self.sock.recv(1)
        if b' 101 ' not in reply.split(b'\r\n')[0]:
            raise RuntimeError(reply.decode(errors='replace'))

    def _send(self, text):
        data = text.encode()
        mask = os.urandom(4)
        n = len(data)
        if n < 126:
            header = struct.pack('>BB', 0x81, 0x80 | n)
        elif n < 65536:
            header = struct.pack('>BBH', 0x81, 0x80 | 126, n)
        else:
            header = struct.pack('>BBQ', 0x81, 0x80 | 127, n)
        self.sock.sendall(header + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _read(self, n):
        buf = b''
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise EOFError('Chrome closed the connection')
            buf += chunk
        return buf

    def _receive(self):
        message = b''
        while True:
            first, second = self._read(2)
            n = second & 0x7f
            if n == 126:
                n = struct.unpack('>H', self._read(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self._read(8))[0]
            message += self._read(n)
            if first & 0x80:   # last fragment
                return json.loads(message)

    # --- commands and events
    def call(self, method, **params):
        """Send a command and return its result; events that arrive meanwhile are kept."""
        self.id += 1
        self._send(json.dumps({'id': self.id, 'method': method, 'params': params}))
        while True:
            message = self._receive()
            if message.get('id') == self.id:
                if 'error' in message:
                    raise RuntimeError(f'{method}: {message["error"]}')
                return message.get('result', {})
            self.events.append(message)

    def pump(self, seconds):
        """Collect events for a while."""
        end = time.time() + seconds
        while (left := end - time.time()) > 0:
            self.sock.settimeout(left)
            try:
                self.events.append(self._receive())
            except (socket.timeout, TimeoutError):
                break
            finally:
                self.sock.settimeout(None)

    def next_event(self, method, timeout=10, seen=()):
        """Wait for an event, other than those in seen, and return it (or None)."""
        end = time.time() + timeout
        while True:
            for event in self.events:
                if event.get('method') == method and id(event) not in seen:
                    return event
            if time.time() > end:
                return None
            self.pump(0.1)

    def errors(self):
        """JavaScript errors and console.error messages since the last page load."""
        found = []
        for e in self.events:
            method, p = e.get('method'), e.get('params', {})
            if method == 'Runtime.exceptionThrown':
                details = p['exceptionDetails']
                found.append(details.get('exception', {}).get('description') or details.get('text'))
            elif method == 'Runtime.consoleAPICalled' and p['type'] == 'error':
                found.append(' '.join(str(a.get('value', a.get('description'))) for a in p['args']))
            elif method == 'Log.entryAdded' and p['entry']['level'] == 'error':
                found.append(f'{p["entry"]["text"]} {p["entry"].get("url", "")}'.strip())
        return found

    # --- pages and JavaScript
    def load(self, url, width, height, phone=False, dark=False, reduced_motion=False):
        """Open url in a window of this size and wait for it to load."""
        self.call('Emulation.setDeviceMetricsOverride', width=width, height=height,
                  deviceScaleFactor=1, mobile=phone)
        self.call('Emulation.setEmulatedMedia', features=[
            {'name': 'prefers-color-scheme', 'value': 'dark' if dark else 'light'},
            {'name': 'prefers-reduced-motion', 'value': 'reduce' if reduced_motion else 'no-preference'}])
        self.events.clear()
        self.call('Page.navigate', url=url)
        if not self.next_event('Page.loadEventFired', timeout=20):
            raise RuntimeError(f'{url} did not load')

    def js(self, expression):
        """Evaluate JavaScript in the page and return its value."""
        result = self.call('Runtime.evaluate', expression=expression,
                           returnByValue=True, awaitPromise=True)
        if 'exceptionDetails' in result:
            raise RuntimeError(f'{expression}: {result["exceptionDetails"]}')
        return result['result'].get('value')

    def wait(self, expression, timeout=10):
        """Wait until a JavaScript expression is truthy; return its value, or None."""
        end = time.time() + timeout
        while time.time() < end:
            value = self.js(expression)
            if value:
                return value
            self.pump(0.1)
        return None

    def settle(self):
        """Wait for smooth scrolling to finish."""
        last, still = None, 0
        for _ in range(50):
            y = self.js('scrollY')
            still = still + 1 if y == last else 0
            if still >= 3:
                return
            last = y
            self.pump(0.1)

    # --- input, as a visitor would give it
    def mouse(self, x, y, *kinds):
        for kind in kinds or ('mousePressed', 'mouseReleased'):
            self.call('Input.dispatchMouseEvent', type=kind, x=x, y=y, button='left', clickCount=1)

    def center(self, selector):
        return self.js(f"""(() => {{
            const r = document.querySelector({json.dumps(selector)}).getBoundingClientRect();
            return [r.left + r.width / 2, r.top + r.height / 2]; }})()""")

    def click(self, selector):
        self.mouse(*self.center(selector))
        self.pump(0.2)

    def key(self, key, code=None, keycode=0):
        for kind in ('keyDown', 'keyUp'):
            self.call('Input.dispatchKeyEvent', type=kind, key=key, code=code or key,
                      windowsVirtualKeyCode=keycode)
        self.pump(0.1)

    def type(self, text):
        self.call('Input.insertText', text=text)
