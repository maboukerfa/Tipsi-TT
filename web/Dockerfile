FROM node:22-alpine AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1

COPY package.json package-lock.json ./
RUN npm ci

# Next.js fixes the forwarding address at build time, not at startup.
ARG API_URL
ENV API_URL=$API_URL
# Where the browser sends the card. Empty: the page's host, port 8011.
ARG NEXT_PUBLIC_PSP_URL
ENV NEXT_PUBLIC_PSP_URL=$NEXT_PUBLIC_PSP_URL
COPY . .
RUN npm run build

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production HOSTNAME=0.0.0.0 NEXT_TELEMETRY_DISABLED=1
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
USER node

CMD ["node", "server.js"]
