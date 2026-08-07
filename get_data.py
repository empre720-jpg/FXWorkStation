import MetaTrader5 as mt5
import pandas as pd
import os

# =========================
# 設定
# =========================
SYMBOL = "USDJPY"
TIMEFRAME = mt5.TIMEFRAME_M1
BARS = 1000

SAVE_DIR = "data"
SAVE_FILE = f"{SYMBOL}_M1.parquet"


# =========================
# MT5接続
# =========================
if not mt5.initialize():
    print("MT5接続失敗")
    print(mt5.last_error())
    quit()

print("MT5接続成功")


# =========================
# シンボル確認
# =========================
if not mt5.symbol_select(SYMBOL, True):
    print(f"{SYMBOL} が見つかりません")
    mt5.shutdown()
    quit()


# =========================
# M1データ取得
# =========================
rates = mt5.copy_rates_from_pos(
    SYMBOL,
    TIMEFRAME,
    0,
    BARS
)

if rates is None or len(rates) == 0:
    print("価格データを取得できませんでした")
    print(mt5.last_error())
    mt5.shutdown()
    quit()


# =========================
# DataFrameへ変換
# =========================
df = pd.DataFrame(rates)

df["time"] = pd.to_datetime(
    df["time"],
    unit="s"
)


# =========================
# 保存フォルダ作成
# =========================
os.makedirs(SAVE_DIR, exist_ok=True)

save_path = os.path.join(
    SAVE_DIR,
    SAVE_FILE
)


# =========================
# Parquet保存
# =========================
df.to_parquet(
    save_path,
    engine="pyarrow",
    index=False
)


# =========================
# 確認表示
# =========================
print()
print(df.head())

print()
print("保存完了")
print("保存先:", save_path)
print("データ件数:", len(df))


# =========================
# MT5切断
# =========================
mt5.shutdown()