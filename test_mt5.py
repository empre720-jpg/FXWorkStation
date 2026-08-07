import MetaTrader5 as mt5

# MT5へ接続
if not mt5.initialize():
    print("接続失敗")
    print(mt5.last_error())
    quit()

print("接続成功")

# 口座情報
account = mt5.account_info()

if account:
    print("ログイン:", account.login)
    print("サーバー:", account.server)
    print("残高:", account.balance)

mt5.shutdown()