FROM node:24-alpine
WORKDIR /app
COPY server.mjs ./
RUN mkdir /data && chown node:node /data
USER node
ENV OUTBOX_DIR=/data PORT=8080
EXPOSE 8080
CMD ["node", "server.mjs"]
