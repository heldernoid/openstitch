# ---- Build stage ----
FROM node:25-alpine@sha256:bdf2cca6fe3dabd014ea60163eca3f0f7015fbd5c7ee1b0e9ccb4ced6eb02ef4 AS builder
WORKDIR /app

RUN npm install -g pnpm@12.29.0

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .

# Build with empty backend URLs so the frontend uses relative paths,
# which Nginx then proxies to the backend container.
ARG VITE_HTTP_BACKEND_URL=""
ARG VITE_WS_BACKEND_URL=""
ENV VITE_HTTP_BACKEND_URL=${VITE_HTTP_BACKEND_URL}
ENV VITE_WS_BACKEND_URL=${VITE_WS_BACKEND_URL}
RUN pnpm build

# ---- Serve stage ----
FROM nginx:alpine@sha256:25a0ee122bb000ec1286aa01f6dd34c8e01fb1a2c730e723398c513093cdc2c8
# The base image is behind on security updates more often than not.
RUN apk upgrade --no-cache
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 3000
CMD ["nginx", "-g", "daemon off;"]
