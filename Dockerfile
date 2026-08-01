FROM node:22-alpine AS dependencies

WORKDIR /app
COPY apps/dashboard/package.json apps/dashboard/package-lock.json ./
RUN npm ci

FROM dependencies AS build

ARG NEXT_PUBLIC_ORYN_EDGE_BASE_URL=http://localhost:8080
ENV NEXT_PUBLIC_ORYN_EDGE_BASE_URL=${NEXT_PUBLIC_ORYN_EDGE_BASE_URL}

COPY apps/dashboard/ ./
RUN npm run build

FROM node:22-alpine AS runtime

ENV NODE_ENV=production \
    HOSTNAME=0.0.0.0 \
    PORT=3000

WORKDIR /app
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static

USER node
EXPOSE 3000
CMD ["node", "server.js"]
