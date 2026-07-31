FROM node:24-alpine AS build

RUN corepack enable && corepack prepare pnpm@11.3.0 --activate

WORKDIR /app

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml .npmrc ./
COPY apps/web/package.json ./apps/web/package.json
COPY packages/typescript/api-client/package.json ./packages/typescript/api-client/package.json

RUN pnpm install --frozen-lockfile

COPY apps/web ./apps/web
COPY packages/typescript/api-client ./packages/typescript/api-client

RUN pnpm --filter @alphalens/web build

FROM nginx:1.29-alpine

COPY infra/docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/apps/web/dist /usr/share/nginx/html

EXPOSE 80
