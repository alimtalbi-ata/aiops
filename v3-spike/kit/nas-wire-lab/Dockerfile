ARG LAB_BASE=docker.io/library/node:24.24.0-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8
FROM $LAB_BASE AS nfs-build
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl gcc make flex bison pkg-config libtirpc-dev rpcsvc-proto libc6-dev \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL --retry 2 --max-time 60 https://github.com/unfs3/unfs3/releases/download/unfs3-0.11.0/unfs3-0.11.0.tar.gz -o /tmp/unfs3.tar.gz \
    && echo '42ef63cd949b65a4ead30bee269703059a8c4269bef6aa1533215ad1c2a26d6f  /tmp/unfs3.tar.gz' | sha256sum -c - \
    && tar -C /tmp -xzf /tmp/unfs3.tar.gz \
    && cd /tmp/unfs3-0.11.0 && ./configure && make -j2

FROM $LAB_BASE AS nfs
RUN apt-get update && apt-get install -y --no-install-recommends libtirpc3 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=nfs-build /tmp/unfs3-0.11.0/unfsd /usr/local/bin/unfsd
COPY exports /etc/unfs.exports
COPY fixture.txt /export/fixture.txt
USER 1000:1000
RUN /usr/local/bin/unfsd -T -s -e /etc/unfs.exports
ENTRYPOINT ["/usr/local/bin/unfsd","-d","-t","-p","-s","-n","2049","-m","2049","-e","/etc/unfs.exports","-i","/tmp/unfsd.pid"]

FROM $LAB_BASE AS smb
RUN apt-get update && apt-get install -y --no-install-recommends python3-impacket \
    && rm -rf /var/lib/apt/lists/*
COPY smb.py /opt/smb.py
COPY fixture.txt /share/fixture.txt
ENV PYTHONDONTWRITEBYTECODE=1
USER 1000:1000
ENTRYPOINT ["/usr/bin/python3","/opt/smb.py"]

FROM $LAB_BASE AS probe
RUN apt-get update && apt-get install -y --no-install-recommends libnfs-utils smbclient \
    && rm -rf /var/lib/apt/lists/*
COPY probe.sh /opt/probe.sh
USER 1000:1000
ENTRYPOINT ["sh","/opt/probe.sh"]

FROM smb AS smb-capacity
COPY smb-capacity.py capacity-control.py /opt/
ENTRYPOINT ["/usr/bin/python3","/opt/smb-capacity.py"]

FROM probe AS capacity-client
COPY capacity-client.sh /opt/capacity-client.sh
ENTRYPOINT ["/bin/sh","/opt/capacity-client.sh"]
