# Podman 上の研究室用 DFT クラスタ PoC

Linux ホストまたは macOS の Podman Machine 上で、Slurm のジョブ投入、資源要求に応じた配置、待ち行列、DFT 計算の結果回収を試せます。Ubuntu 22.04 LTS の計算用イメージと、それに Web UI を追加したイメージから次の4コンテナを起動します。

| ホスト名 | 役割 | 割当枠 |
| --- | --- | --- |
| web | Cockpit、PAM、ブラウザ端末、個人のジョブ管理 | 投入専用 |
| control | slurmctld、Slurm クライアント、投入ユーザー lab | 管理専用 |
| worker1 | slurmd、Quantum ESPRESSO | 1 CPU、768 MiB |
| worker2 | slurmd、Quantum ESPRESSO | 1 CPU、768 MiB |

各ノードで MUNGE が稼働します。秘密鍵は初回起動時に生成し、専用ボリュームに保存します。Podman の専用ネットワークと DNS を使い、Web UI のみホストのループバックアドレスにポートを公開します。ログインしたユーザーの UID/GID を全ノードで揃え、Slurm に引き継ぎます。

## 起動

Podman、Bash、[just](https://just.systems/man/en/packages.html) を用意します。macOS では Podman Machine を起動しておきます（初回のみ `podman machine init`、停止中なら `podman machine start`）。Linux では Podman 4.3 以降でコンテナ間 DNS と `--init` を有効にします。初回ビルドには Docker Hub と Ubuntu のパッケージミラーへの接続が必要です。

リポジトリのルートで次を実行します。

```bash
just up
just passwd lab          # 初回のパスワード設定
just passwd researcher   # 2人目のログインを許可する場合
```

計算ノードが登録され、Web UI が応答するとコマンドが終了します。ブラウザで [http://127.0.0.1:8787](http://127.0.0.1:8787) を開いてください。起動時に別のポートを指定する例は `just up 8788` です。終了時は `just down` で Web UI とクラスタをまとめて停止します。

認証機能がない旧版から更新するときは、ジョブ終了後に旧版のフォアグラウンド Web UI を Ctrl+C で閉じ、`git pull` → `just down` → `just up` → `just passwd lab` を実行します。計算結果と Slurm 状態のボリュームは再利用します。

起動後は同じ端末から状態を確認し、計算を投入できます。

```bash
just status
just qe                  # 同梱の Si サンプルを投入
just exec squeue -u lab
```

管理・計算ノードだけを起動するには `./cluster up`、キューの動作確認には `just queue-test`、コマンド一覧の表示には `just --list` を使います。各レシピは既存の `./cluster` コマンドを呼び出します。

`up` はイメージがなければビルドし、両ノードが登録されるまで待ちます。`queue-test` は空き2台に1 CPUのジョブを3件投入します。2台で同時実行、残り1件が待機していることを確認してから先行ジョブを解放し、全3件の正常終了を検査します。実行ごとのスナップショットと標準出力は共有ボリュームの `/project/queue-test.*` に残ります。

## ログイン・認可・ブラウザ端末

ブラウザで [http://127.0.0.1:8787](http://127.0.0.1:8787) を開き、設定したユーザー名とパスワードでログインします。Cockpit が PAM でパスワードと `dft-users` グループへの所属を確認し、その Unix ユーザーのプロセスでジョブ操作と端末を実行します。初期パスワードはありません。`just passwd 名前` は Podman を操作できる管理者がホストで実行します。パスワードの bcrypt ハッシュは web 専用の永続ボリュームに保存します。

| アカウント | UID/GID | DFT 入力・結果の場所 |
| --- | --- | --- |
| lab | 2000 | `/project`（旧版の計算結果を引き継ぎます） |
| researcher | 2001 | `/home/researcher` |

Podman を操作するホスト管理者がアカウントとクラスタを管理します。Web の両ユーザーともノードの空き状況を確認でき、自分のジョブを投入・監視・取消できます。端末からの操作にも Slurm のジョブ所有者チェックと Linux のファイル権限が適用されます。管理者がメンバーを追加するには `auth/users.conf` に未使用のユーザー名と固定 UID を追記し、ジョブ終了後に `just down && just build && just up`、続いて `just passwd 名前` を実行します。既存の UID は維持します。

画面上部の「端末」で同じページに Cockpit の xterm.js 端末を開けます。折りたたんで再表示しても、そのページを開いている間はシェルが続きます。Web コンテナで `whoami`、`sinfo`、`squeue --me` などを実行できます。ホームディレクトリは計算ノードと共有します。DFT 計算は Slurm 経由で投入してください。「ジョブ投入」では自分の作業場所に置いた入力ファイルか同梱サンプルを選べます。計算ログには直近50件の出力ファイルの末尾 64 KiB を表示します。「ログアウト」でセッションを終了します。

ポートはホストのループバックで公開します。遠隔利用は手元の端末で `ssh -L 8787:127.0.0.1:8787 ユーザー名@計算ホスト` を実行し、同じ URL を開きます。`just start` と `just run` も認証付きの `just up` を起動します。

## モニター・履歴・予約

- **モニター** は各ワーカー内の研究室ユーザーのプロセスを5秒ごとにサンプリングし、直近5分の CPU とメモリを描画します。CPU は連続するサンプルに存在したプロセスの CPU 時間差で、1コアを100%とします。メモリは RSS の合計です。短時間のプロセスはサンプルから漏れる場合があり、共有ページは重複して数えます。Slurm の割当枠も併記します。
- **ジョブ履歴** は Slurm の終了フックでジョブ番号・名前・結果・開始と終了・実行ノード・終了コードをユーザー別 SQLite に記録し、直近100件を表示します。標準の QE ジョブは入力ファイルのパスを出力ログに書きます。端末からの `sbatch` も履歴の対象で、`just down` 後も名前付きボリュームに残ります。記録はこの版の導入以降です。端末での直接の `pw.x` 実行は対象外です。
- **予約カレンダー** では日付、ワーカー、開始時刻、利用時間（1〜60分）を選びます。時刻はブラウザのタイムゾーンで表示します。Slurm の advance reservation として1ノードを確保し、重複する時間帯はスケジューラが拒否します。自分の予約は取り消せます。他のメンバーには使用予定のノードと時間帯が見えます。カレンダーは Slurm が保持する予約を表示します。
- **予約枠で計算する** には「モニター」の「ジョブ投入」で「利用する予約」を選び、枠内で終了できる制限時間を指定します。開始前に投入したジョブは、Slurm が開始時刻まで待機させます。

旧版からの更新は実行中のジョブが終了してから `git pull && just down && just up` を実行してください。既存のパスワードとホームを再利用します。

## Quantum ESPRESSO の計算

```bash
just qe
just exec squeue -u lab
# 例えば投入時に返ったジョブ番号が 4 の場合
just exec cat /project/si-4.out
```

`qe` は `examples/si.sbatch` を投入します。Si ダイヤモンド構造の2原子セル、1プロセス、2×2×2 の k 点格子、20 Ry で SCF を実行します。擬ポテンシャルは Ubuntu の quantum-espresso-data に同梱された Si.pz-vbc.UPF を使います。これらは実行確認用の条件です。ログ冒頭の実行ノード、収束、全エネルギー、末尾の `JOB DONE.` を確認できます。波動関数などの一時ファイルはワーカー固有の `/scratch` に書き、ジョブの終了時に片付けます。

手元の入力ファイルも共有領域に置いて投入できます。擬ポテンシャルのディレクトリは絶対パス、ワーカーの一時領域に置く outdir は相対パスで指定します。

```bash
just exec tee /project/my.in < examples/si.in >/dev/null
just qe /project/my.in
```

`just exec` は lab として `/project` でコマンドを実行します。例えば `just exec scancel 123` で自分のジョブを取り消せます。ホストへ結果を取り出すには `just exec cat /project/si-4.out > si-4.out` のように実行します。

## 停止と再開

キューと実行中のジョブを `just status` で確認し、計算が終了してから `just down` で4コンテナを停止・削除します。共有データ、MUNGE 鍵、コントローラーの状態は名前付きボリュームに残り、次の `just up` で再利用します。設定や同梱例を変更したら、ジョブ終了後に `just down && just build && just up` で反映できます。

## この PoC で確認できる範囲

Slurm は各ノードで予約済みの CPU とメモリを考慮してジョブを配置します。ホストの CPU 使用率による再配置、物理マシン間の性能差、複数ノードにまたがる MPI 性能はこの検証の対象外です。CPU とメモリの数値はスケジューラ上の予約枠です。OS ユーザーとファイル権限で作業領域を分けています。ジョブ単位の cgroups による強制制限は未構成です。

この段階では共有ストレージを単一ホスト上の Podman ボリュームで模擬します。FreeIPA/SSSD、NFSv4、Tailscale、SlurmDBD/QoS、GPU は含みません。各ホストに割り当てる物理資源と利用者認証は実機導入時に設計します。

## 動作確認結果

Chromium から researcher でログインし、Web 画面から投入した Si 計算の正常終了、端末の UID 2001、ログアウトを確認しました。lab と researcher の同時ログインでは、他人のログ読み取りとジョブ取消が拒否され、所有者の取消が成功しました。コンテナ再作成後も同じパスワードでログインでき、以前の計算結果を読めました。

Podman 4.3.1 で3コンテナを起動し、コンテナの停止・再作成後にも検証しました。ジョブ 5 と 6 はそれぞれ worker1 と worker2 で同時に実行され、ジョブ 7 は Resources 待ちのあと worker1 で完了しました。3件とも終了コードは 0 でした。別途 lab が投入した Si の SCF 計算は worker2（ジョブ 4）と worker1（ジョブ 8）でいずれも6反復で収束し、全エネルギーは −15.65756123 Ry でした。

このワークスペースでは、外側の rootless Docker コンテナ `dft-poc-engine` 内で Podman を動かしました。起動済みのクラスタはワークスペースのシェルから次のように確認できます。

```bash
docker exec -w /workspace/dft-cluster dft-poc-engine ./cluster status
docker exec -w /workspace/dft-cluster dft-poc-engine ./cluster exec cat /project/si-8.out
```

研究室の Linux ホストでは、上記「起動」のとおり Podman を直接使用します。
