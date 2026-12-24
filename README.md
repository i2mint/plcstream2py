
# plcstream2py
stream2py interface to PLC data


To install:	```pip install plcstream2py```


Works with `python-snap7` 1.x, 2.x and 3.x (the pure-Python 3.x client needs no native library). `plcstream2py.snap7_compat` is the only place that knows the differences.

## Use

Say what to read, where the PLC is, and iterate over the polls:

```python
from snap7.util import get_bool, get_real

from plcstream2py.plc import PlcReader
from plcstream2py.raw_plc import PlcDataItem, S7AreaDB, S7WLBit, S7WLReal

items = [
    PlcDataItem(
        key="temperature", area=S7AreaDB, word_len=S7WLReal, db_number=3,
        start=2, amount=1, convert=get_real,
    ),
    PlcDataItem(
        key="led", area=S7AreaDB, word_len=S7WLBit, db_number=3,
        start=0 * 8 + 1,  # a bit is addressed by its bit offset: byte 0, bit 1
        amount=1, convert=get_bool, convert_args=(0, 0),
    ),
]

with PlcReader("192.0.2.10", items_to_read=items, rack=0, slot=0, sleep_time=1.0) as plc:
    for poll in plc:
        print(poll)
        # [{'key': 'temperature', 'value': 21.5, 'bt': 1700000000000000},
        #  {'key': 'led', 'value': True, 'bt': 1700000000000000}]
```

An item that could not be read has `None` as its value and the exception under `'error'`; the others of the same poll are not affected. When a whole poll fails, it is skipped, and `plc.last_error` holds the exception until a poll succeeds. After a lost connection that does not happen by itself: `close()` and `open()` the reader again.
