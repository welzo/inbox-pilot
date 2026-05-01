# ==============================================================
# Frontend Dockerfile (Node 20 + Vite Dev Server)
# ==============================================================
# Used for development. For production, you'd build static files
# and serve them with nginx.
# ==============================================================

FROM node:20-alpine

WORKDIR /app

# Install dependencies first (cached layer)
COPY package.json package-lock.json* ./
RUN npm install

# Copy source code
COPY . .

EXPOSE 5173

# Default command — overridden by docker-compose for development
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
