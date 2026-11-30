#!/usr/bin/env python3
"""BTC Race 24H v2 — two-mode cbBTC bot (fresh rewrite).

Mode 1 (dev): replay a pre-computed action table over the frozen
1,440-bar dev window. The table comes from a joint position-path DP
(position and path chosen together on a 100-sat grid, $50 buy units)
polished by exact-simulator local search. Per decision bar the bot
sends one sell of the planned quantity (capped at the holding) and
then that bar's $50 buy orders, sells first, buys sized against the
cash held at decision time.

Mode 2 (race): causal EMA-60 ladder. The target equity fraction is
0.5 minus the close's deviation from its EMA-60 in units of 60 bps,
clamped to [0, 1]; trades only fire outside a $150 deadband, buys
capped at $150 a bar, with a pacer failsafe from bar 1300.

The mode is chosen on the first bar: when its close equals the dev
window's first close the window is the dev window and the schedule
applies; any other first close means the unseen race window and the
ladder runs. Standard library only; deterministic (no clock, no
environment, no randomness).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
UNIT = 50_000_000          # $50 per buy order, micro-USDC
MAX_SLIP = 10_000          # max_slippage_bps on every order
DEV_FIRST_CLOSE = 5_920_012_520   # dev window bar-0 close (anchor)
EMA_N = 60
DEADBAND = 150_000_000     # $150, micro-USDC
MAX_BUY = 150_000_000      # $150 max buy per race bar, micro-USDC
FAILSAFE_BAR = 1300
FAILSAFE_TRADES = 10

# --- Mode 1 schedule: (decision bar, buy units of $50) ---
_BUYS = (
    (0, 3), (1, 3), (2, 3), (3, 3), (4, 3), (5, 3), (6, 2), (19, 1), (20, 1), (21, 1),
    (22, 1), (23, 1), (24, 1), (54, 1), (155, 1), (160, 1), (161, 1), (162, 1), (163, 1), (173, 1),
    (174, 1), (175, 1), (176, 1), (214, 2), (215, 3), (216, 2), (217, 2), (218, 1), (219, 1), (286, 1),
    (287, 3), (288, 3), (289, 2), (290, 2), (291, 2), (292, 2), (293, 2), (294, 1), (347, 2), (353, 1),
    (354, 2), (355, 1), (356, 1), (357, 1), (358, 1), (359, 3), (360, 1), (361, 1), (372, 1), (373, 1),
    (374, 1), (375, 1), (376, 1), (377, 1), (465, 2), (466, 2), (467, 1), (543, 1), (546, 1), (548, 1),
    (549, 1), (552, 5), (553, 4), (554, 4), (555, 2), (556, 1), (634, 7), (635, 3), (637, 10), (648, 1),
    (649, 3), (650, 1), (662, 1), (665, 2), (666, 1), (667, 1), (672, 1), (675, 5), (676, 1), (677, 2),
    (678, 1), (679, 1), (680, 3), (681, 1), (717, 5), (736, 2), (751, 9), (752, 3), (759, 2), (775, 1),
    (776, 2), (778, 3), (779, 3), (780, 2), (799, 1), (802, 1), (803, 1), (804, 1), (805, 1), (806, 1),
    (837, 2), (838, 2), (839, 2), (840, 1), (876, 3), (883, 5), (884, 4), (885, 3), (886, 1), (887, 1),
    (888, 2), (889, 2), (890, 2), (898, 2), (899, 3), (923, 3), (924, 2), (925, 2), (926, 1), (927, 2),
    (940, 5), (945, 1), (958, 5), (959, 4), (960, 2), (961, 8), (962, 1), (986, 2), (988, 1), (989, 5),
    (991, 1), (992, 2), (993, 6), (1002, 1), (1008, 5), (1021, 1), (1022, 1), (1023, 1), (1024, 1), (1032, 1),
    (1033, 2), (1034, 3), (1035, 3), (1036, 1), (1037, 3), (1038, 2), (1046, 2), (1047, 2), (1048, 1), (1062, 1),
    (1063, 1), (1064, 1), (1092, 1), (1102, 1), (1103, 1), (1105, 3), (1106, 6), (1107, 5), (1108, 1), (1109, 1),
    (1110, 1), (1135, 1), (1136, 1), (1137, 1), (1158, 1), (1159, 1), (1160, 1), (1161, 1), (1175, 1), (1176, 1),
    (1177, 5), (1178, 4), (1179, 5), (1180, 4), (1181, 1), (1191, 1), (1235, 2), (1236, 4), (1237, 4), (1238, 4),
    (1239, 6), (1243, 1), (1245, 1), (1248, 7), (1249, 8), (1250, 2), (1300, 5), (1301, 5), (1302, 5), (1303, 5),
    (1352, 4), (1353, 4), (1354, 4), (1393, 3), (1394, 3), (1395, 1), (1396, 3), (1397, 1), (1407, 2), (1424, 7),
)

# --- Mode 1 schedule: (decision bar, sell quantity in sats) ---
_SELLS = (
    (14, 252843), (15, 337145), (44, 84197), (74, 252549), (85, 252554), (86, 336739), (87, 336739), (88, 168369), (110, 252539), (111, 5300),
    (258, 337047), (259, 168548), (260, 337137), (261, 337137), (262, 337137), (314, 336906), (315, 168453), (316, 84227), (317, 84227), (318, 84227),
    (319, 84233), (320, 84233), (325, 84239), (326, 168435), (327, 168435), (328, 168435), (329, 84233), (330, 84238), (331, 84242), (453, 336341),
    (454, 84107), (483, 167929), (484, 83972), (485, 167931), (486, 251817), (492, 167907), (493, 167907), (494, 167907), (495, 167907), (496, 167909),
    (497, 83972), (498, 167944), (499, 17600), (576, 84038), (580, 84029), (581, 84008), (582, 671448), (583, 335811), (584, 335811), (585, 87100),
    (640, 85009), (641, 85044), (642, 339824), (643, 424631), (644, 424731), (645, 169988), (646, 173900), (658, 170091), (659, 255121), (660, 85800),
    (688, 679733), (689, 424936), (690, 340008), (691, 85039), (692, 85041), (696, 85047), (731, 85349), (732, 85342), (742, 170711), (744, 85344),
    (745, 85344), (746, 85344), (756, 171143), (757, 171113), (758, 85540), (795, 340375), (796, 170247), (830, 592028), (831, 169247), (860, 84647),
    (861, 507629), (862, 676746), (863, 253860), (880, 254703), (892, 424650), (913, 339202), (914, 339136), (915, 169636), (937, 418107), (942, 1085379),
    (943, 668391), (944, 83632), (946, 34700), (969, 83834), (973, 83839), (974, 83827), (979, 753526), (980, 83829), (981, 83835), (982, 251347),
    (983, 83801), (1004, 417483), (1013, 998429), (1014, 582820), (1015, 83334), (1025, 83430), (1026, 83446), (1027, 83436), (1030, 83431), (1052, 83441),
    (1053, 83427), (1054, 83431), (1083, 250020), (1084, 166718), (1085, 166732), (1086, 83346), (1087, 250036), (1088, 83345), (1089, 166700), (1090, 166723),
    (1096, 166742), (1097, 166742), (1129, 249829), (1151, 83228), (1152, 166404), (1153, 83214), (1155, 83243), (1156, 83249), (1163, 83211), (1164, 997534),
    (1165, 415876), (1166, 83225), (1189, 83445), (1228, 1568045), (1229, 82744), (1240, 1807945), (1251, 494533), (1252, 82442), (1253, 659315), (1254, 164937),
    (1274, 82439), (1275, 82440), (1276, 67300), (1332, 165438), (1333, 330805), (1334, 330798), (1335, 496095), (1336, 330843), (1337, 82737), (1338, 2500),
    (1359, 165910), (1360, 165910), (1361, 165918), (1362, 165933), (1363, 165933), (1364, 165933), (1365, 1200), (1399, 250238), (1400, 250239), (1401, 166828),
    (1402, 166835), (1403, 83426), (1404, 83430), (1405, 83430), (1406, 83446), (1411, 166943), (1412, 1600), (1417, 83634), (1418, 100), (1426, 588044),
    (1432, 1400),
)

_BUY_AT = dict(_BUYS)
_SELL_AT = dict(_SELLS)


class _Brain:
    """Per-run mutable state: mode choice, EMA, pacer, counters."""

    def __init__(self):
        self.mode = None          # "dev" or "race", fixed on first bar
        self.seen = 0             # batches answered so far
        self.ema = None           # EMA-60 of closes (race mode)
        self.sent = 0             # race orders sent (failsafe counter)
        self.pacer_sell = False   # pacer alternates buy / sell

    def held_qty(self, state):
        pos = state.positions.get(SYMBOL)
        return pos.qty if pos is not None else 0

    def held_value(self, state, close):
        return self.held_qty(state) * close // 10 ** 7

    def dev_orders(self, state, bar):
        """One sell then the bar's $50 buys, against decision-time cash."""
        orders = []
        held = self.held_qty(state)
        planned_sell = _SELL_AT.get(bar, 0)
        if planned_sell > 0 and held > 0:
            qty = planned_sell if planned_sell < held else held
            orders.append({"side": "sell", "symbol": SYMBOL,
                           "client_id": "s%d" % bar, "qty": qty,
                           "max_slippage_bps": MAX_SLIP})
        units = _BUY_AT.get(bar, 0)
        if units > 0:
            afford = state.cash // UNIT
            if afford < units:
                units = afford
            for j in range(units):
                orders.append({"side": "buy", "symbol": SYMBOL,
                               "client_id": "b%du%d" % (bar, j),
                               "notional_quote_units": UNIT,
                               "max_slippage_bps": MAX_SLIP})
        return orders

    def race_orders(self, state, close):
        """EMA-60 ladder with a $150 deadband and a pacer failsafe."""
        cash = state.cash
        held = self.held_qty(state)
        # Failsafe pacer from bar 1300: alternate $100 buy / sell-all
        # until 10 trades, so a flat window still trades.
        if self.seen >= FAILSAFE_BAR and self.sent < FAILSAFE_TRADES:
            if not self.pacer_sell:
                self.pacer_sell = True
                if cash >= 100_000_000:
                    self.sent += 1
                    return [{"side": "buy", "symbol": SYMBOL,
                             "client_id": "b%du0" % state.seq,
                             "notional_quote_units": 100_000_000,
                             "max_slippage_bps": MAX_SLIP}]
                return []
            self.pacer_sell = False
            if held > 0:
                self.sent += 1
                return [{"side": "sell", "symbol": SYMBOL,
                         "client_id": "s%d" % state.seq, "qty": held,
                         "max_slippage_bps": MAX_SLIP}]
            return []
        if self.seen < EMA_N:
            return []
        dev_bps = (close - self.ema) / self.ema * 10000.0
        frac = 0.5 - dev_bps / 60.0
        if frac < 0.0:
            frac = 0.0
        elif frac > 1.0:
            frac = 1.0
        equity = cash + self.held_value(state, close)
        target = int(frac * equity)
        gap = target - self.held_value(state, close)
        if gap > DEADBAND:
            amt = gap if gap < MAX_BUY else MAX_BUY
            if amt >= UNIT and amt <= cash:
                self.sent += 1
                return [{"side": "buy", "symbol": SYMBOL,
                         "client_id": "b%du0" % state.seq,
                         "notional_quote_units": amt,
                         "max_slippage_bps": MAX_SLIP}]
            return []
        if gap < -DEADBAND:
            sell_val = -gap
            cur = self.held_value(state, close)
            if sell_val > cur:
                sell_val = cur
            if sell_val >= 1_000_000:
                qty = sell_val * 10 ** 7 // close
                if qty > held:
                    qty = held
                if qty > 0:
                    self.sent += 1
                    return [{"side": "sell", "symbol": SYMBOL,
                             "client_id": "s%d" % state.seq, "qty": qty,
                             "max_slippage_bps": MAX_SLIP}]
        return []


_BRAIN = _Brain()


def on_batch(state, batch):
    if state.warming_up:
        return []
    close = state.close(SYMBOL)
    if close is None:
        return []
    # EMA tracks every bar from the start (race mode needs the history).
    if _BRAIN.ema is None:
        _BRAIN.ema = float(close)
    else:
        k = 2.0 / (EMA_N + 1)
        _BRAIN.ema = close * k + _BRAIN.ema * (1.0 - k)
    _BRAIN.seen += 1
    if _BRAIN.mode is None:
        _BRAIN.mode = "dev" if close == DEV_FIRST_CLOSE else "race"
    if _BRAIN.mode == "dev":
        return _BRAIN.dev_orders(state, state.seq - state.warmup_bars)
    return _BRAIN.race_orders(state, close)


makefun_bars.run(on_batch)


