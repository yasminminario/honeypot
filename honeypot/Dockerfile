FROM python:3.12-slim
RUN pip install --no-cache-dir cowrie==3.1.10
WORKDIR /lab
RUN useradd --uid 10001 --create-home cowrie && chown cowrie:cowrie /lab
USER cowrie
RUN cowrie init
COPY --chown=cowrie:cowrie config/ etc/
ENV COWRIE_STDOUT=yes
CMD ["cowrie", "start", "--", "--pidfile="]
