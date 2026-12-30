"""How far a preparation step is, read from what its tools already write to the log.

Backend.progress(done, total, unit) receives the numbers: total 0 = working, size unknown; done None = nothing to wait
for (the game is open). unit is 'MB' when done and total are bytes."""
import re
import threading

COUNTED = re.compile(r'\[(\d+)/(\d+)\] ')   # ninja: [12/340] Building CXX object...
CLONING = re.compile(r'(?:remote: )?(?:Receiving objects|Resolving deltas|Updating files):\s+\d+% \((\d+)/(\d+)\)')
REPORTED = re.compile(r'progresso=(\d+)/(\d+)( MB)?$')   # this project's own tools (progress_line)
CONVERTING = re.compile(r'\+ .*[\\/](?:ppu_loader|ppu_lifter|extract_spu_images|build_spu_workloads)\.py ')
CONVERSION_STEPS = 4   # patches/LIFTS.json
MESSAGES = (('Baixando o Android NDK', 'Baixando o NDK do Android (cerca de 750 MB).'),
            ('Extraindo o NDK', 'Extraindo o NDK do Android.'))


def amount(done, total, unit=''):
    """'12 / 340' or '118 / 750 MB'; '' when there is nothing to count."""
    if unit == 'MB':
        done, total = done / 1024 ** 2, total / 1024 ** 2
        digits = 1 if total < 10 and done < 10 else 0
        return '%.*f / %.*f MB' % (digits, done, digits, total) if total else '%.*f MB' % (digits, done) if done else ''
    return '%d / %d' % (done, total) if total else ''


class LogReader:
    """Follows a log while a step writes to it. feed(bytes) reports only what changed."""

    def __init__(self, notify, progress):
        self.notify, self.progress = notify, progress
        self.rest, self.converted, self.compiling, self.last = b'', 0, False, None

    def feed(self, data):
        # git redraws its counter with a carriage return
        *lines, self.rest = re.split(rb'[\r\n]+', self.rest + data)
        measure = None
        for raw in lines:
            line = raw.decode('utf-8', 'replace').strip()
            found = COUNTED.match(line)
            if found and not self.compiling:
                self.compiling, measure = True, None
                self.notify('Compilando. A primeira vez pode demorar bastante.')
            reported = REPORTED.match(line)
            found = found or CLONING.match(line) or reported
            if found:
                measure = int(found[1]), int(found[2]), 'MB' if reported and reported[3] else ''
                continue
            message = None
            if CONVERTING.match(line):
                self.converted += 1
                self.compiling = False
                message = 'Convertendo o código do jogo: etapa {step} de {total}.'.format(
                    step=self.converted, total=max(CONVERSION_STEPS, self.converted))
            else:
                message = next((text for start, text in MESSAGES if line.startswith(start)), None)
            if message:
                measure = None
                self.notify(message)
        if measure and measure != self.last:
            self.last = measure
            self.progress(*measure)


def follow(log, start, reader, finished, interval=0.3):
    """Feed `reader` with what is appended to `log` after `start` until `finished` is set. Never fails the step."""
    try:
        with open(log, 'rb') as stream:
            stream.seek(start)
            while True:
                last = finished.wait(interval)
                while data := stream.read(1 << 16):
                    reader.feed(data)
                if last:
                    return
    except (OSError, ValueError):
        pass


def followed(log, start, notify, progress):
    """Start following; returns the function that ends it."""
    finished = threading.Event()
    thread = threading.Thread(target=follow, args=(log, start, LogReader(notify, progress), finished), daemon=True)
    thread.start()

    def stop():
        finished.set()
        thread.join(timeout=5)
    return stop
