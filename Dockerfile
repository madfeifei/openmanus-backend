FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Clone OpenManus
RUN git clone https://github.com/FoundationAgents/OpenManus.git /app/OpenManus

# Install OpenManus dependencies
WORKDIR /app/OpenManus
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers (optional, for browser automation)
RUN playwright install-deps && playwright install

# Copy backend code
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

# Create config directory
RUN mkdir -p /app/OpenManus/config

# Expose port
EXPOSE 8000

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PORT=8000

# Run the application
CMD ["python", "main.py"]
