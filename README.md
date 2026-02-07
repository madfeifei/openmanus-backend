# OpenManus Node.js Backend

Standalone Node.js backend for OpenManus web application, providing tRPC API and database persistence.

## Features

- **tRPC API** - Type-safe API endpoints
- **MySQL Database** - Chat sessions and messages persistence
- **User Authentication** - Manus OAuth integration
- **CORS Enabled** - Cross-origin requests support

## Tech Stack

- Node.js 20+
- Express 4
- tRPC 11
- Drizzle ORM
- MySQL/TiDB

## Getting Started

### Prerequisites

- Node.js 20 or higher
- pnpm (or npm/yarn)
- MySQL database

### Installation

```bash
# Install dependencies
pnpm install

# Configure environment variables
cp .env.example .env
# Edit .env with your actual values

# Push database schema
pnpm db:push

# Start development server
pnpm dev
```

### Production Deployment

```bash
# Build for production
pnpm build

# Start production server
pnpm start
```

## Environment Variables

See `.env.example` for required environment variables.

Key variables:
- `DATABASE_URL` - MySQL connection string
- `PORT` - Server port (default: 3001)
- `JWT_SECRET` - Secret for JWT signing
- `OAUTH_SERVER_URL` - Manus OAuth server URL
- `VITE_APP_ID` - Manus app ID

## API Endpoints

- `GET /health` - Health check endpoint
- `POST /api/trpc/*` - tRPC API endpoints

## Deployment

### Railway

1. Create a new project on Railway
2. Connect your GitHub repository
3. Set environment variables in Railway dashboard
4. Deploy!

Railway will automatically:
- Install dependencies
- Run build command
- Start the server

## Development

```bash
# Run in development mode with hot reload
pnpm dev

# Type check
pnpm tsc --noEmit

# Database migrations
pnpm db:push
```

## Project Structure

```
src/
  _core/          # Core functionality (auth, context, etc.)
  routers.ts      # tRPC router definitions
  db.ts           # Database helpers
  chatDb.ts       # Chat-specific database operations
  index.ts        # Server entry point
drizzle/
  schema.ts       # Database schema
  migrations/     # Database migrations
shared/
  const.ts        # Shared constants
  types.ts        # Shared types
```

## License

MIT
