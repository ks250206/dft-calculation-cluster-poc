# Podman 上の研究室用 DFT クラスタ PoC

Linux ホストまたは macOS の Podman Machine 上で、Slurm のジョブ投入、資源要求に応じた配置、待ち行列、DFT 計算の結果回収を試せます。Ubuntu 22.04 LTS の計算用イメージと、それに Web UI を追加したイメージから次の4コンテナを起動します。

| ホスト名 | 役割 | 割当枠 |
| --- | --- | --- |
| web | ブラウザからのジョブ投入と監視 | 投入専用 |
| control | slurmctld、Slurm クライアント、投入ユーザー lab | 管理専用 |
| worker1 | slurmd、Quantum ESPRESSO | 1 CPU、768 MiB |
| worker2 | slurmd、Quantum ESPRESSO | 1 CPU、768 MiB |

各ノードで MUNGE が稼働します。秘密鍵は初回起動時に生成し、専用ボリュームに保存します。Podman の専用ネットワークと DNS を使い、Web UI のみホストのループバックアドレスにポートを公開します。ジョブは各コンテナ共通の UID/GID 2000 の lab で実行します。

## 起動

Podman、Bash、[just](https://just.systems/man/en/packages.html) を用意します。macOS では Podman Machine を起動しておきます（初回のみ `podman machine init`、停止中なら `podman machine start`）。Linux では Podman 4.3 以降でコンテナ間 DNS と `--init` を有効にします。初回ビルドには Docker Hub と Ubuntu のパッケージミラーへの接続が必要です。

リポジトリのルートで次を実行します。

```bash
just up
```

計算ノードが登録され、Web UI が応答するとコマンドが終了します。ブラウザで [http://127.0.0.1:8787](http://127.0.0.1:8787) を開いてください。起動時に別のポートを指定する例は `just up 8788` です。終了時は `just down` で Web UI とクラスタをまとめて停止します。

以前の版で `mounts[@]: unbound variable` が出た場合も、`git pull` のあとそのまま `just up` を実行できます。作成済みの計算用イメージ、コンテナ、ボリュームを再利用します。

起動後は同じ端末から状態を確認し、計算を投入できます。

```bash
just status
just qe                  # 同梱の Si サンプルを投入
just exec squeue -u lab
```

管理・計算ノードだけを起動するには `./cluster up`、キューの動作確認には `just queue-test`、コマンド一覧の表示には `just --list` を使います。各レシピは既存の `./cluster` コマンドを呼び出します。

`up` はイメージがなければビルドし、両ノードが登録されるまで待ちます。`queue-test` は空き2台に1 CPUのジョブを3件投入します。2台で同時実行、残り1件が待機していることを確認してから先行ジョブを解放し、全3件の正常終了を検査します。実行ごとのスナップショットと標準出力は共有ボリュームの `/project/queue-test.*` に残ります。

## Web UI

ブラウザで [http://127.0.0.1:8787](http://127.0.0.1:8787) を開きます。各ノードの空き CPU と Slurm のキューは5秒ごとに更新されます。「ジョブ投入」で同梱の Si サンプルまたは `/project` 直下に置いた入力ファイル（例 `my.in`）を選び、ジョブ名、メモリ、制限時間を指定します。ジョブキューから取り消しができ、計算ログから直近50件の `si-<ジョブ番号>.out` の末尾 64 KiB を読めます。ログの表示は開いた時点の内容です。

これは共通ユーザー `lab` として操作する単一ユーザー向けの PoC です。Web サーバーはホストのループバックアドレスで待ち受けます。リモートの計算ホストで動かす場合は、手元の端末から `ssh -L 8787:127.0.0.1:8787 ユーザー名@計算ホスト` で転送し、同じ URL を開きます。ホストで Web UI をフォアグラウンド実行する従来の方法も使えます（Python 3.8 以降で `just start`、終了は Ctrl+C）。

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

Slurm は各ノードで予約済みの CPU とメモリを考慮してジョブを配置します。ホストの CPU 使用率による再配置、物理マシン間の性能差、複数ノードにまたがる MPI 性能はこの検証の対象外です。CPU とメモリの数値はスケジューラ上の予約枠です。ジョブ単位の cgroups による強制制限や、研究室メンバー間の隔離は構成していません。

この段階では共有ストレージを単一ホスト上の Podman ボリュームで模擬します。FreeIPA/SSSD、NFSv4、Tailscale、SlurmDBD/QoS、GPU は含みません。各ホストに割り当てる物理資源と利用者認証は実機導入時に設計します。

## 動作確認結果

Podman 4.3.1 で3コンテナを起動し、コンテナの停止・再作成後にも検証しました。ジョブ 5 と 6 はそれぞれ worker1 と worker2 で同時に実行され、ジョブ 7 は Resources 待ちのあと worker1 で完了しました。3件とも終了コードは 0 でした。別途 lab が投入した Si の SCF 計算は worker2（ジョブ 4）と worker1（ジョブ 8）でいずれも6反復で収束し、全エネルギーは −15.65756123 Ry でした。

このワークスペースでは、外側の rootless Docker コンテナ `dft-poc-engine` 内で Podman を動かしました。起動済みのクラスタはワークスペースのシェルから次のように確認できます。

```bash
docker exec -w /workspace/dft-cluster dft-poc-engine ./cluster status
docker exec -w /workspace/dft-cluster dft-poc-engine ./cluster exec cat /project/si-8.out
```

研究室の Linux ホストでは、上記「起動」のとおり Podman を直接使用します。
