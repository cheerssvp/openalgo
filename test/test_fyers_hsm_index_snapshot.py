"""Fyers HSM: an index snapshot no longer swallows the snapshots after it in the frame.

An index snapshot (data type 83, topic "if|...") ends with the same trailer as a
scrip snapshot: 2 skipped bytes, multiplier, precision and three length-prefixed
strings (the official fyers_apiv3 SDK reads it). The parser stopped after the
index's six price fields, so the next byte it read as a data type was 0
("Unknown data type: 0, skipping") and it abandoned the rest of the frame.
Updates for a topic with no snapshot are skipped, so every option subscribed in
the same frame as an index never ticked: NIFTY streamed, its options did not.

The frame below is the one HSM sent on 17-Dec-2026 for NIFTY + NIFTY 22-Dec
25500 CE/PE (374 bytes; values from the capture), built byte for byte.
"""

import struct

import pytest

from broker.fyers.streaming.fyers_hsm_websocket import FyersHSMWebSocket
from utils.logging import get_logger

NULL = -2147483648
IDX, CE, PE = "if|nse_cm|Nifty 50", "sf|nse_fo|58588", "sf|nse_fo|58589"
IDX_ID, CE_ID, PE_ID = 0, 256, 512


def _frame(*scrips):
    return bytearray(
        bytes([0, 0, 6, 0, 0, 0, 0]) + struct.pack("!H", len(scrips)) + b"".join(scrips)
    )


def _snapshot(topic_id, topic, values, strings):
    body = bytes([83]) + struct.pack("H", topic_id) + bytes([len(topic)]) + topic.encode()
    body += bytes([len(values)]) + b"".join(struct.pack(">i", v) for v in values)
    body += b"\x00\x00" + struct.pack(">H", 1) + bytes([2])
    for s in strings:
        body += bytes([len(s)]) + s.encode()
    return body


def _update(topic_id, values):
    return bytes([85]) + struct.pack("H", topic_id) + bytes([len(values)]) + b"".join(
        struct.pack(">i", v) for v in values
    )


def _scrip(topic_id, topic, ltp, token, symbol):
    values = [ltp] + [NULL] * (len(FyersHSMWebSocket.DATA_FIELDS) - 1)
    return _snapshot(topic_id, topic, values, ("nse_fo", token, symbol))


INDEX_SNAP = _snapshot(
    IDX_ID, IDX, [2566025, 2560000, 2570000, 2555000, 2558000, NULL], ("nse_cm", "Nifty 50", "Nifty 50")
)
CE_SNAP = _scrip(CE_ID, CE, 27120, "58588", "NSE:NIFTY26D2225500CE")
PE_SNAP = _scrip(PE_ID, PE, 6485, "58589", "NSE:NIFTY26D2225500PE")


@pytest.fixture()
def ws():
    """The real HSM parser, with no socket."""
    w = object.__new__(FyersHSMWebSocket)
    w.logger = get_logger("test_hsm_index")
    w.subscriptions, w.scrips_data, w.index_data, w.depth_data = {}, {}, {}, {}
    w.symbol_mappings = {IDX: "NSE:NIFTY50-INDEX", CE: "NSE:NIFTY26D2225500CE", PE: "NSE:NIFTY26D2225500PE"}
    w.on_error_callback = None
    w.got = []
    w.on_message_callback = w.got.append
    return w


def test_snapshots_after_an_index_are_not_dropped(ws):
    ws._parse_binary_message(_frame(INDEX_SNAP, CE_SNAP, PE_SNAP))
    assert [(d["hsm_token"], d["ltp"]) for d in ws.got] == [(IDX, 2566025), (CE, 27120), (PE, 6485)]
    assert ws.subscriptions == {IDX_ID: IDX, CE_ID: CE, PE_ID: PE}


def test_option_after_an_index_keeps_ticking(ws):
    ws._parse_binary_message(_frame(INDEX_SNAP, CE_SNAP, PE_SNAP))
    ws.got.clear()
    ws._parse_binary_message(_frame(_update(CE_ID, [27300])))
    assert [(d["hsm_token"], d["ltp"]) for d in ws.got] == [(CE, 27300)]


def test_index_price_scale_unchanged(ws):
    """The trailer's multiplier/precision are kept; they match the defaults the
    mapper used before (1, 2), so the index price itself does not change."""
    ws._parse_binary_message(_frame(INDEX_SNAP, CE_SNAP))
    idx = ws.got[0]
    assert (idx["multiplier"], idx["precision"]) == (1, 2)
    assert idx["original_symbol"] == "NSE:NIFTY50-INDEX" and "symbol" not in idx


def test_index_last_in_frame(ws):
    ws._parse_binary_message(_frame(CE_SNAP, PE_SNAP, INDEX_SNAP))
    assert [d["hsm_token"] for d in ws.got] == [CE, PE, IDX]
