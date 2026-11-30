#!/bin/sh
set -eu

case "$PORTFOLIO_DESTINATION" in
  database:5432|database:27017) ;;
  *) echo "Destino SSH fora da lista de permissão" >&2; exit 1 ;;
esac

if [ ! -s /hostkeys/ssh_host_ed25519_key ]; then
  ssh-keygen -q -t ed25519 -N '' -f /hostkeys/ssh_host_ed25519_key
fi

cp /run/portfolio/client.pub /home/analyst/.ssh/authorized_keys
chown -R analyst:analyst /home/analyst/.ssh
chmod 0700 /home/analyst/.ssh
chmod 0600 /home/analyst/.ssh/authorized_keys

cat > /run/sshd/portfolio.conf <<EOF
Port 2222
HostKey /hostkeys/ssh_host_ed25519_key
AuthorizedKeysFile .ssh/authorized_keys
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
PermitRootLogin no
AllowUsers analyst
AllowTcpForwarding local
PermitOpen $PORTFOLIO_DESTINATION
PermitListen none
GatewayPorts no
AllowAgentForwarding no
X11Forwarding no
PermitTTY no
PermitTunnel no
PermitUserEnvironment no
ForceCommand /bin/false
LogLevel VERBOSE
EOF

/usr/sbin/sshd -t -f /run/sshd/portfolio.conf
exec /usr/sbin/sshd -D -e -f /run/sshd/portfolio.conf
