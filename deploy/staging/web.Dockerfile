ARG NODE_IMAGE=node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202
ARG NGINX_IMAGE=nginx:stable-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce
FROM ${NODE_IMAGE} AS build
WORKDIR /build
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY apps/web/index.html apps/web/tsconfig.json apps/web/vite.config.ts ./
COPY apps/web/src ./src
RUN VITE_ASK_MODE=live VITE_ASK_API_BASE=/api npm run build

FROM ${NGINX_IMAGE}
ARG STAGING_RELEASE=phase9-r1
COPY deploy/staging/nginx.conf /etc/nginx/nginx.conf
COPY --from=build /build/dist /usr/share/nginx/html
RUN printf '%s\n' "$STAGING_RELEASE" > /usr/share/nginx/html/release.txt
USER nginx
ENTRYPOINT ["nginx", "-g", "daemon off;"]
