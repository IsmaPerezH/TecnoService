FROM node:22-alpine

RUN apk add --no-cache tzdata git

WORKDIR /app

COPY package*.json ./
RUN npm install --omit=dev

COPY index.mjs ./

RUN mkdir -p /app/tsee_auth_info && chown -R node:node /app
USER node

ENV PORT=8080
ENV TZ=America/Mexico_City

EXPOSE 8080

CMD ["node", "index.mjs"]
