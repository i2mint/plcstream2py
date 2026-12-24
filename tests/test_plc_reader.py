"""PlcReader and PlcRawRead over their life: open, poll, close, open again.

No PLC and no network: ``snap7.client.Client`` is replaced by a client that keeps to the
rule that matters here, that nothing may be asked of it once it is destroyed.
"""

import threading
import time

import pytest

PATIENCE_S = 10  # for a loaded machine; nothing waits this long when all is well


def wait_until(condition):
    deadline = time.monotonic() + PATIENCE_S
    while not condition():
        assert time.monotonic() < deadline, 'waited too long'
        time.sleep(0.005)


class _Client:
    instances = []

    def __init__(self):
        self.is_connected = self.is_destroyed = False
        self.instances.append(self)

    def connect(self, *address):
        assert not self.is_destroyed, 'a destroyed client was asked to connect'
        self.is_connected = True

    def get_connected(self):
        return self.is_connected

    def disconnect(self):
        self.is_connected = False

    def destroy(self):
        self.is_destroyed = True

    def get_cpu_info(self):
        raise RuntimeError('no cpu info')

    get_cpu_state = get_pdu_length = get_cpu_info


@pytest.fixture
def clients(snap7_layout, monkeypatch):
    """The clients made so far, for each layout of snap7."""
    from plcstream2py import raw_plc

    monkeypatch.setattr(_Client, 'instances', [])
    monkeypatch.setattr(raw_plc.snap7.client, 'Client', _Client)
    return _Client.instances


@pytest.fixture
def answers(clients, monkeypatch):
    """What a poll gives: a value, an exception, or a function to call."""
    from plcstream2py import raw_plc

    answers = {'now': 1}

    def read_items(self, items):
        answer = answers['now']
        if callable(answer):
            answer = answer(self._plc)
        if isinstance(answer, Exception):
            raise answer
        return [{'key': 'k', 'value': answer, 'bt': 0}]

    monkeypatch.setattr(raw_plc.PlcRawRead, 'read_items', read_items)
    return answers


def _reader(sleep_time=0.01):
    from plcstream2py.plc import PlcReader

    return PlcReader(
        '127.0.0.1', items_to_read=[], rack=0, slot=0, sleep_time=sleep_time
    )


def _next_value(reader):
    polls = []
    wait_until(lambda: polls.append(reader.read()) or polls[-1] is not None)
    return polls[-1][0]['value']


def test_a_reader_can_be_opened_again(answers, clients):
    reader = _reader()
    for value in (1, 2, 3):
        answers['now'] = value
        with reader:
            assert _next_value(reader) == value  # and nothing left from the last time
    assert [client.is_destroyed for client in clients] == [True] * 3


def test_opening_twice_leaves_one_connection_and_one_thread(answers, clients):
    reader = _reader()
    reader.open()
    first_thread = reader._data_read_thread
    reader.open()
    try:
        assert not first_thread.is_alive()
        assert [client.is_connected for client in clients] == [False, True]
        assert _next_value(reader) == 1
    finally:
        reader.close()


def test_close_waits_for_the_poll_in_progress(answers):
    is_reading, may_end = threading.Event(), threading.Event()
    destroyed_at_the_end = []

    def slow_read(client):
        is_reading.set()
        may_end.wait(PATIENCE_S)
        destroyed_at_the_end.append(client is None or client.is_destroyed)
        return 1

    answers['now'] = slow_read
    reader = _reader()
    reader.open()
    assert is_reading.wait(PATIENCE_S)
    threading.Timer(0.2, may_end.set).start()
    reader.close()
    assert destroyed_at_the_end == [False]


def test_close_does_not_wait_for_the_time_between_two_polls(answers):
    reader = _reader(sleep_time=3600)
    reader.open()
    _next_value(reader)
    closing = threading.Thread(target=reader.close, daemon=True)
    closing.start()
    closing.join(PATIENCE_S)
    assert not closing.is_alive()


def test_close_and_open_from_two_threads_take_turns(answers, monkeypatch):
    def slowly(method):
        def slow_method(self, *args):
            time.sleep(0.002)  # as a real one takes, leaving time for the other thread
            return method(self, *args)

        return slow_method

    from plcstream2py.raw_plc import PlcRawRead

    for name in ('connect', 'disconnect', 'destroy'):
        monkeypatch.setattr(_Client, name, slowly(getattr(_Client, name)))
    monkeypatch.setattr(PlcRawRead, 'close', slowly(PlcRawRead.close))
    reader = _reader(sleep_time=0.001)
    errors = []

    def close():
        try:
            reader.close()
        except Exception as error:
            errors.append(error)

    reader.open()
    for _ in range(30):  # what stopping and starting a StreamBuffer comes down to
        closing = threading.Thread(target=close, daemon=True)
        closing.start()
        reader.open()
        closing.join(PATIENCE_S)
        assert not closing.is_alive()
        # Open or closed, whichever came last; but not polling without a connection
        thread = reader._data_read_thread
        assert (thread is not None) == (reader._plc_raw_reader._plc is not None)
    reader.close()
    assert errors == []
    assert all(client.is_destroyed for client in _Client.instances)


def test_close_from_within_a_poll_stops_the_polling(answers):
    reader = _reader()
    answers['now'] = lambda client: reader.close() or 1
    reader.open()
    thread = reader._data_read_thread
    thread.join(PATIENCE_S)
    assert not thread.is_alive()
    assert _next_value(reader) == 1
    answers['now'] = 2
    with reader:
        assert _next_value(reader) == 2


def test_open_from_within_a_poll_is_refused(answers):
    reader = _reader()
    answers['now'] = lambda client: reader.open()
    reader.open()
    wait_until(lambda: isinstance(reader.last_error, RuntimeError))
    assert 'within a poll' in str(reader.last_error)
    reader.close()
    assert all(client.is_destroyed for client in _Client.instances)


def test_close_can_be_called_twice_or_before_open(answers):
    reader = _reader()
    reader.close()
    assert reader.open()
    reader.close()
    reader.close()


def test_the_polling_thread_does_not_keep_the_process_alive(answers):
    with _reader() as reader:
        assert reader._data_read_thread.daemon


def test_polling_goes_on_after_any_error(answers):
    error = TypeError('a mistake in an item')
    answers['now'] = error
    with _reader() as reader:
        wait_until(lambda: reader.last_error is error)
        answers['now'] = 5
        assert _next_value(reader) == 5
        assert reader.last_error is None


def test_an_item_that_fails_does_not_cost_the_others(clients, monkeypatch):
    from plcstream2py import raw_plc, snap7_compat

    def read_data_items(client, items):
        items[1].Result = 0x0A  # the status of an address that does not exist
        for item in items:
            item.pData[0] = 7
        return items

    def refuse(status):
        if status:
            raise RuntimeError(f'status {status}')

    monkeypatch.setattr(raw_plc, 'read_data_items', read_data_items)
    monkeypatch.setattr(raw_plc, 'check_error', refuse)

    def item(key, convert_args=(0,)):
        return raw_plc.PlcDataItem(
            area=snap7_compat.S7AreaDB,
            word_len=snap7_compat.S7WLByte,
            db_number=1,
            start=0,
            amount=1,
            key=key,
            convert=raw_plc.get_byte,
            convert_args=convert_args,
        )

    items = [item('good'), item('no such address'), item('wrong', (0, 1)), item('last')]
    good, bad_status, bad_convert, last = raw_plc.PlcRawRead(
        '127.0.0.1', rack=0, slot=0
    ).read_items(items)

    bt = good['bt']
    assert good == {'key': 'good', 'value': 7, 'bt': bt}
    assert last == {'key': 'last', 'value': 7, 'bt': bt}
    assert (bad_status['value'], bad_status['bt']) == (None, bt)
    assert 'status 10' in str(bad_status['error'])
    assert bad_convert['value'] is None
    assert isinstance(bad_convert['error'], TypeError)
