"""Thin, snap7-level access to values stored in a Siemens S7 PLC.

:class:`PlcDataItem` describes a single value to read -- where it lives in the PLC
(area, word length, DB number, start offset, amount) and how to turn the bytes that
come back into a Python value. :class:`PlcRawRead` connects to a PLC and reads a list
of those items in one multi-variable request.

It works with ``python-snap7`` 1.x, 2.x and 3.x: the names that moved between them
come from :mod:`plcstream2py.snap7_compat`. :mod:`plcstream2py.plc` builds the
streaming interface on top of it.
"""

import ctypes
import logging
from contextlib import suppress
from dataclasses import dataclass
from typing import Optional
from collections.abc import Callable

from plcstream2py.snap7_compat import (
    SNAP7_ERRORS,
    S7DataItem,
    # what a PlcDataItem is described with, to be imported from here too
    S7AreaDB,
    S7WLBit,
    S7WLReal,
    S7WLByte,
    S7WLWord,
    S7WLDWord,
    WORD_LEN_BYTES,
    _read_each_data_item,
    check_error,
    read_data_items,
)

from stream2py import SourceReader
import snap7

logger = logging.getLogger(__name__)


def get_byte(_bytearray, byte_index):
    """
    Get the boolean value from location in bytearray
    """
    return _bytearray[byte_index]


@dataclass
class PlcDataItem:
    area: int
    word_len: int
    db_number: int
    start: int
    amount: int

    key: str  # for multiple items read, represents key name in returned dictionary
    convert: (
        snap7.util.get_bool
        or snap7.util.get_real
        or snap7.util.get_real
        or snap7.util.get_int
        or snap7.util.get_string
        or snap7.util.get_dword
    )
    convert_args: Optional or None

    def __init__(
        self,
        area: int,
        word_len: int,
        db_number: int,
        start: int,
        amount: int,
        key: str,
        convert: Callable,
        convert_args: Optional or None = None,
    ):

        self.area = area
        self.word_len = int(word_len)
        self.db_number = int(db_number)
        self.start = eval(str(start))
        self.amount = int(amount)
        self.key = str(key)
        self.convert = convert
        self.convert_args = convert_args

        # allocate memory for data
        _size = WORD_LEN_BYTES.get(self.word_len, 0)

        assert _size != 0, "Unknown word len"

        logger.debug(
            "PlcDataItem %s: size = %s, amount = %s", self.key, _size, self.amount
        )

        try:
            self.buffer = ctypes.create_string_buffer(_size * self.amount)
        except Exception as ex:
            logger.error(
                "Failed to allocate string buffer for item %s: %s", self.key, ex
            )
            return

        try:
            self.buffer = ctypes.cast(
                ctypes.pointer(self.buffer), ctypes.POINTER(ctypes.c_uint8)
            )
        except Exception as ex:
            logger.error("Failed to cast buffer for item %s: %s", self.key, ex)
            return

    def get_item(self):
        return S7DataItem(
            Area=self.area,
            WordLen=self.word_len,
            DBNumber=self.db_number,
            Start=self.start,
            Amount=self.amount,
            pData=self.buffer,
        )

    def decode_item(self, item_read: S7DataItem):
        check_error(item_read.Result)

        if self.convert_args is not None:
            return self.convert(item_read.pData, *self.convert_args)
        else:
            return self.convert(item_read.pData, 0)


class PlcRawRead:
    def __init__(self, ip_address: str, *, rack: int, slot: int, tcp_port: int = 102):

        self._plc = snap7.client.Client()
        self._ip_address = ip_address
        self._rack = rack
        self._slot = slot
        self._tcp_port = tcp_port

        self.plc_info = {}

    def open(self):
        if self._plc is None:  # closed before, and a destroyed client cannot connect
            self._plc = snap7.client.Client()
        self._plc.connect(self._ip_address, self._rack, self._slot, self._tcp_port)
        return self._plc.get_connected()

    @classmethod
    def todict(cls, struct):
        return {field: getattr(struct, field) for field, _ in struct._fields_}

    def get_info(self):
        if self._plc is not None and self._plc.get_connected():
            with suppress(*SNAP7_ERRORS):
                self.plc_info.update(cpu_info=self.todict(self._plc.get_cpu_info()))

            with suppress(*SNAP7_ERRORS):
                self.plc_info.update(cpu_state=self._plc.get_cpu_state())

            with suppress(*SNAP7_ERRORS):
                self.plc_info.update(pdu_len=self._plc.get_pdu_length())

        return self.plc_info

    def close(self):
        if self._plc is None:
            return
        client, self._plc = self._plc, None
        try:
            if client.get_connected():
                client.disconnect()
        finally:
            client.destroy()

    def write_items(self, items: list[PlcDataItem]) -> bool:
        return False

    def read_items(self, items: list[PlcDataItem]) -> list[dict] or None:
        """Read all the items, in one request if the PLC accepts it.

        :return: a dict with ``key``, ``value`` and ``bt`` (timestamp) for each item, or
            None when the request as a whole failed. An item that the PLC refuses, or
            whose bytes ``convert`` cannot take, has None as its value and the exception
            under ``error``; the other items are not affected.
        :raises Exception: the client's own error when the connection failed or, with
            python-snap7 3.x, when no item at all could be read
        """
        _items = (S7DataItem * len(items))()
        for _i in range(0, len(items)):
            _items[_i] = items[_i].get_item()

        errors = [None] * len(items)
        try:
            items_read = read_data_items(self._plc, _items)
        except Exception as error:
            errors = _read_each_data_item(self._plc, _items, error)
            items_read = _items
        if items_read is None:
            return None

        _bt = SourceReader.get_timestamp()
        result = []
        for _idx in range(0, len(items)):
            reading = {"key": items[_idx].key, "value": None, "bt": _bt}
            try:
                if errors[_idx] is not None:
                    raise errors[_idx]
                reading["value"] = items[_idx].decode_item(items_read[_idx])
            except Exception as error:
                reading["error"] = error
            result.append(reading)

        return result
