FROM alpine:3.22
RUN apk add --no-cache openssh-client && adduser -D lab
USER lab
ENTRYPOINT ["ssh", "-N", "-p", "2222", "-o", "UserKnownHostsFile=/dev/null", "-o", "StrictHostKeyChecking=no", "-o", "PreferredAuthentications=password", "-o", "NumberOfPasswordPrompts=1", "cyberbee-lab@cowrie"]
