FROM docker.io/library/ubuntu:22.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      munge slurm-client slurmctld slurmd quantum-espresso quantum-espresso-data \
    && rm -rf /var/lib/apt/lists/* /etc/munge/munge.key \
    && groupadd --gid 2000 lab && useradd --uid 2000 --gid lab --create-home --shell /bin/bash lab \
    && install -d -o slurm -g slurm -m 0750 /var/lib/slurm/controller \
    && install -d -m 0755 /var/lib/slurm/worker \
    && install -d -o lab -g lab -m 0750 /project \
    && install -d -m 1777 /scratch \
    && test -s /usr/share/espresso/pseudo/Si.pz-vbc.UPF
COPY auth/users.conf /etc/dft-users.conf
COPY auth/install-users /usr/local/sbin/dft-install-users
RUN /usr/local/sbin/dft-install-users
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*
LABEL org.dft-cluster.dashboard="1"
COPY monitor/record-job monitor/sample-worker.py /opt/dft/monitor/
COPY slurm.conf /etc/slurm/slurm.conf
COPY entrypoint /usr/local/bin/dft-entrypoint
COPY examples/ /opt/dft/examples/
WORKDIR /project
ENTRYPOINT ["/usr/local/bin/dft-entrypoint"]
