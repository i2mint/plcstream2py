# Changelog

## 0.0.8

- `PlcReader` can be opened again after `close()`, and so can `PlcRawRead`.
- `PlcReader.close()` waits for the poll in progress before it disconnects. Called from within a poll, it only stops the polling; `open()` raises `RuntimeError` there.
- The polling thread no longer keeps the process alive when `close()` is forgotten.
- One item that cannot be read no longer costs the values of the others. (With python-snap7 3.x, whose client refuses the whole request for one bad item, the items of that poll are then read one request each. An address that is always refused costs this on every poll, so take it out of a long list.) Its reading has `None` as `value` and the exception under a new key, `error`; readings without an error look as before. `PlcRawRead.read_items` used to raise the exception, and still does when the connection failed or, with python-snap7 3.x, when no item could be read.
- Any error during a poll is kept in `PlcReader.last_error`, and polling goes on. Errors that did not come from snap7 used to end the polling thread without a word.
- The example code is out of the modules (`plcstream2py.raw_plc.read_items` and the two `__main__` blocks); the README has an example.
