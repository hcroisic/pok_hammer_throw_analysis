# Image du front : serveur de développement Vite (suffisant pour la démo, cadrage section 7).
FROM node:22-slim

WORKDIR /app

# 1) Dépendances seules : couche en cache tant que package-lock.json ne change pas.
COPY package.json package-lock.json ./
RUN npm ci

# 2) Code du front.
COPY . .

EXPOSE 5173
# --host 0.0.0.0 : sans lui, Vite n'écoute que dans le conteneur et reste injoignable.
CMD ["npx", "vite", "--host", "0.0.0.0", "--port", "5173"]
