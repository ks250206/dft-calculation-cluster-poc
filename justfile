set positional-arguments

# クラスタを起動し、Web UI をフォアグラウンドで実行する
start port="8787": up (web port)

alias run := start

# クラスタを起動し、計算ノードの登録を待つ
up:
    ./cluster up

# 起動済みのクラスタに接続する Web UI を実行する
web port="8787":
    ./cluster web --port "$1"

# 計算ノードとジョブキューを表示する
status:
    ./cluster status

# 同梱の Si サンプルまたは指定した入力ファイルで SCF 計算を投入する
qe *input:
    ./cluster qe "$@"

# 3件のジョブでキューの動作を検証する
queue-test:
    ./cluster queue-test

# 投入ノードの /project で lab としてコマンドを実行する
exec +command:
    ./cluster exec "$@"

# コンテナイメージをビルドする
build:
    ./cluster build

# クラスタを停止し、共有データを保持する
down:
    ./cluster down
