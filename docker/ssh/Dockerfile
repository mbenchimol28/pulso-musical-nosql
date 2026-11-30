FROM alpine:3.22
RUN apk add --no-cache openssh-server openssh-keygen \
    && adduser -D -s /bin/sh analyst \
    && passwd -d analyst \
    && mkdir -p /var/empty /run/sshd /home/analyst/.ssh
COPY start.sh /usr/local/bin/start-ssh
RUN chmod 0755 /usr/local/bin/start-ssh
ENTRYPOINT ["/usr/local/bin/start-ssh"]
