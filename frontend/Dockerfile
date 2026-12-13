FROM node:22-alpine AS build

# Etiqueta visible del corpus; se fija en tiempo de build (Vite la incrusta).
ARG VITE_CORPUS_LABEL=
ENV VITE_CORPUS_LABEL=$VITE_CORPUS_LABEL

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY . .
RUN npm run build

FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
