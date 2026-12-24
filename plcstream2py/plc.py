"""A ``stream2py`` source reader for Siemens S7 PLC data.

:class:`PlcReader` wraps :class:`plcstream2py.raw_plc.PlcRawRead` in a
``stream2py.SourceReader``: opening it starts a background thread that polls the PLC
for a fixed list of :class:`plcstream2py.raw_plc.PlcDataItem` values, and ``read``
pops the readings that have accumulated since the last call.

Importing this module needs ``python-snap7`` (which wraps the native ``snap7``
library); reading anything from it also needs a reachable PLC.
"""

import logging
import threading
from collections import deque
from typing import Any

from stream2py import SourceReader
from stream2py.utility.typing_hints import ComparableType

from plcstream2py.raw_plc import PlcRawRead, PlcDataItem

# what a PlcDataItem is described with, to be imported from here too
from plcstream2py.raw_plc import get_byte
from plcstream2py.snap7_compat import S7AreaDB, S7WLReal, S7WLBit, S7WLByte

logger = logging.getLogger(__name__)


class PlcReader(SourceReader):
    """
    TODO: Finish class implementation
    """

    #: Least wait (s) after a failed poll, so ``sleep_time=0`` cannot spin on errors.
    MIN_RETRY_WAIT_S = 0.1

    def __init__(
        self,
        ip_address: str,
        *,
        items_to_read: list[PlcDataItem],
        rack: int,
        slot: int,
        tcp_port: int = 102,
        sleep_time=1.0,
    ):

        self._init_kwargs = {
            k: v for k, v in locals().items() if k not in ("self", "__class__")
        }

        self._ip_address = ip_address
        self._rack = rack
        self._slot = slot
        self._tcp_port = tcp_port
        self._items_to_read = items_to_read
        self._sleep_time = sleep_time

        # validate IP address
        import socket

        socket.inet_aton(self._ip_address)  # validate IP Address
        self._plc_raw_reader = PlcRawRead(
            self._ip_address,
            rack=self._rack,
            slot=self._slot,
            tcp_port=self._tcp_port,
        )

        self.bt = None
        self._start_time = None
        self._open_close_lock = threading.RLock()  # one at a time (open calls close)
        self._data_read_thread_exit = threading.Event()
        self._data_read_thread = None
        self.data = deque()
        self.plc_info = dict()
        self.last_error = None  # the error of the latest failed poll, else None

        self.reader_thread = None

    def _stream_thread(self):
        _sleep_time = self.sleep_time_on_read_none_s

        while not self._data_read_thread_exit.is_set():
            try:
                data_item = self._plc_raw_reader.read_items(self._items_to_read)
            except Exception as error:
                # A failed poll, whatever the reason (e.g. a dropped connection, or an item
                # the client refuses), must not kill the thread silently: the reader would
                # then look alive and never produce data again. Record it, skip this poll,
                # and try again after the usual sleep.
                self.last_error = error
                logger.warning("PLC read failed, will retry: %r", error)
                self._data_read_thread_exit.wait(
                    max(_sleep_time, self.MIN_RETRY_WAIT_S)
                )
                continue
            self.last_error = None
            self.data.append(data_item)
            self._data_read_thread_exit.wait(
                _sleep_time
            )  # not time.sleep: close() waits

    @property
    def sleep_time_on_read_none_s(self) -> float:
        return self._sleep_time

    def open(self) -> bool:
        """Connect to the PLC and start polling it. Can be called again after ``close``.

        :return: whether the connection was made
        :raises RuntimeError: from within a poll (from the ``convert`` of an item), which
            would have to end first
        """
        if threading.current_thread() is self._data_read_thread:
            raise RuntimeError("open() cannot be called from within a poll")
        with self._open_close_lock:
            if self._data_read_thread is not None:  # still open: start afresh
                self.close()
            if self._plc_raw_reader.open():
                self.data.clear()
                self.last_error = None
                self.bt = self.get_timestamp()
                self._start_time = self.bt
                self.plc_info = self._plc_raw_reader.get_info()
                self._data_read_thread_exit.clear()
                # a daemon, so that a forgotten close() does not keep the process alive
                self._data_read_thread = threading.Thread(
                    target=self._stream_thread, daemon=True
                )
                self._data_read_thread.start()
                return True
            return False

    def read(self, blocking: bool = False, timeout: int = 0) -> Any | None:
        """
        :return: the readings of one poll, as ``PlcRawRead.read_items`` gives them: a list
            of dicts with ``key``, ``value`` and ``bt``, plus ``error`` for an item that
            could not be read. None when there is no new poll.
        """
        if len(self.data):
            return self.data.popleft()

    def close(self) -> None:
        """Close and clean up source reader.
        Will be called when StreamBuffer stops or if an exception is raised during read and append loop.

        Waits for the poll in progress, so as not to take the client away from under it.
        Called from that poll (by the ``convert`` of an item), it can only stop the polling;
        the connection then stays until the next ``close`` or ``open``.
        """
        if threading.current_thread() is self._data_read_thread:
            self._data_read_thread_exit.set()
            return
        with self._open_close_lock:
            self._data_read_thread_exit.set()
            if self._data_read_thread is not None:
                self._data_read_thread.join()
                self._data_read_thread = None
            self._plc_raw_reader.close()

    @property
    def info(self) -> dict:
        _info = {"bt": self.bt}
        _info.update(**self._init_kwargs)
        _info.update(plc_info=self.plc_info)
        return _info

    def key(self, data_item: Any or None) -> ComparableType:

        assert data_item is not None and len(data_item) > 0 and "bt" in data_item[0], (
            "Cannot get key because bt is missing from data_item"
        )

        import operator

        return operator.itemgetter("bt")(data_item[0])
