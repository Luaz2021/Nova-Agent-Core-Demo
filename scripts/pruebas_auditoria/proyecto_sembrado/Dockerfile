FROM node:latest
WORKDIR /app
ENV API_TOKEN=abc123notreal
COPY . .
RUN npm ci
CMD ["node", "server.js"]
