set positional-arguments

# クラスタと Web UI をバックグラウンドで起動する
up port="8787":
    ./cluster up
    ./cluster web-up "$1"

alias start := up
alias run := up

# 起動済みのクラスタの認証付き Web UI を起動する
web port="8787":
    ./cluster web-up "$1"

# 研究室ユーザーの Web パスワードを対話形式で設定する
passwd user:
    ./cluster passwd "$1"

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

# Web UI とクラスタを停止し、共有データを保持する
down:
    ./cluster down
