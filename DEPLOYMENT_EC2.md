# EC2 Deployment Guide

This guide covers deploying the Policy-to-Rules Bot on AWS EC2.

## Prerequisites

- AWS EC2 instance (recommended: t3.medium or larger, Ubuntu 22.04 LTS)
- Security group configured to allow:
  - Port 22 (SSH)
  - Port 8000 (API)
  - Port 9000 (MinIO Console - optional)
  - Port 11434 (Ollama - if using local LLM)

## Step 1: Launch EC2 Instance

1. Launch EC2 instance with Ubuntu 22.04 LTS
2. Minimum requirements:
   - Instance type: `t3.medium` (2 vCPU, 4 GB RAM) or larger
   - Storage: 30 GB minimum (for Docker images and models)
   - Security group: Allow ports 22, 8000, 9000, 11434

## Step 2: Connect to EC2 Instance

```bash
ssh -i your-key.pem ubuntu@your-ec2-ip
```

## Step 3: Update System and Install Dependencies

```bash
# Update system packages
sudo apt-get update
sudo apt-get upgrade -y

# Install required packages
sudo apt-get install -y \
    curl \
    wget \
    git \
    python3 \
    python3-pip \
    python3-venv \
    build-essential \
    libpq-dev \
    pkg-config

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Add current user to docker group (logout/login required)
sudo usermod -aG docker $USER

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose

# Verify installations
docker --version
docker-compose --version
```

**Important**: Logout and login again for docker group to take effect:
```bash
exit
# Then SSH back in
```

## Step 4: Clone Repository

```bash
# Clone your repository
git clone <your-repo-url> policy-to-rules-bot
cd policy-to-rules-bot

# Or if you're uploading files directly:
# Create directory and upload files via SCP or use git
```

## Step 5: Configure Environment Variables

```bash
# Create .env file
cat > .env << 'EOF'
# Application Settings
APP_ENV=production
DEBUG=false
LOG_LEVEL=INFO

# Database Settings
DATABASE_HOST=postgres
DATABASE_PORT=5432
DATABASE_NAME=policy_rules_db
DATABASE_USER=postgres
DATABASE_PASSWORD=your_secure_password_here

# MinIO Settings
MINIO_ENDPOINT=minio:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=your_minio_secret_key_here
MINIO_SECURE=false

# Redis Settings (for Celery)
REDIS_HOST=redis
REDIS_PORT=6379
REDIS_ENABLED=true

# LLM Provider Settings
LLM_PROVIDER=ollama
OLLAMA_API_URL=http://ollama:11434
OLLAMA_MODEL_NAME=mistral:7b

# RAG Pipeline Settings
RAG_USE_SEMANTIC_CHUNKING=true
RAG_USE_RERANKING=true
RAG_USE_COMPRESSION=true
RERANKER_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2

# API Settings
API_HOST=0.0.0.0
API_PORT=8000
API_PREFIX=/api/v1
EOF

# Secure the .env file
chmod 600 .env
```

**Important**: Change all passwords in `.env` file!

## Step 6: Configure Security Group

In AWS Console:
1. Go to EC2 → Security Groups
2. Edit inbound rules for your instance's security group
3. Add rules:
   - Type: Custom TCP, Port: 8000, Source: 0.0.0.0/0 (or your IP)
   - Type: Custom TCP, Port: 9000, Source: Your IP (MinIO console)
   - Type: Custom TCP, Port: 11434, Source: 127.0.0.1/32 (Ollama - local only)

## Step 7: Build and Start Services

```bash
# Build Docker images
docker-compose build

# Start services in detached mode
docker-compose up -d

# Check service status
docker-compose ps

# View logs
docker-compose logs -f app
```

## Step 8: Wait for Services to Initialize

```bash
# Wait for Ollama to download model (first time only - can take 10-20 minutes)
# Monitor logs:
docker-compose logs -f ollama

# Check when Ollama is ready:
docker-compose exec ollama ollama list

# Once you see "mistral:7b" in the list, Ollama is ready
```

## Step 9: Verify Deployment

```bash
# Check API health
curl http://localhost:8000/health

# Check API docs
curl http://localhost:8000/docs

# Check service status
docker-compose ps
```

## Step 10: Set Up as Systemd Service (Optional - Auto-restart)

Create systemd service for auto-restart on reboot:

```bash
# Create service file
sudo tee /etc/systemd/system/policy-rules-bot.service > /dev/null << 'EOF'
[Unit]
Description=Policy-to-Rules Bot Docker Compose
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/home/ubuntu/policy-to-rules-bot
ExecStart=/usr/local/bin/docker-compose up -d
ExecStop=/usr/local/bin/docker-compose down
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
EOF

# Enable and start service
sudo systemctl daemon-reload
sudo systemctl enable policy-rules-bot.service
sudo systemctl start policy-rules-bot.service

# Check status
sudo systemctl status policy-rules-bot.service
```

## Step 11: Set Up Nginx Reverse Proxy (Recommended)

For production, use Nginx as reverse proxy:

```bash
# Install Nginx
sudo apt-get install -y nginx

# Create Nginx configuration
sudo tee /etc/nginx/sites-available/policy-rules-bot > /dev/null << 'EOF'
server {
    listen 80;
    server_name your-domain.com;  # Replace with your domain or EC2 IP

    client_max_body_size 100M;  # Allow large file uploads

    location / {
        proxy_pass http://localhost:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
        proxy_read_timeout 300s;
        proxy_connect_timeout 300s;
    }
}
EOF

# Enable site
sudo ln -s /etc/nginx/sites-available/policy-rules-bot /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

## Step 12: Set Up SSL with Let's Encrypt (Optional)

```bash
# Install Certbot
sudo apt-get install -y certbot python3-certbot-nginx

# Get SSL certificate
sudo certbot --nginx -d your-domain.com

# Auto-renewal is set up automatically
```

## Useful Commands

### View Logs
```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f app
docker-compose logs -f celery_worker
docker-compose logs -f ollama

# Last 100 lines
docker-compose logs --tail 100 app
```

### Restart Services
```bash
# Restart all
docker-compose restart

# Restart specific service
docker-compose restart app
docker-compose restart celery_worker
```

### Stop Services
```bash
docker-compose down
```

### Update Application
```bash
# Pull latest code
git pull

# Rebuild and restart
docker-compose build
docker-compose up -d

# Or force recreate
docker-compose up -d --force-recreate
```

### Check Resource Usage
```bash
# Docker stats
docker stats

# Disk usage
df -h
docker system df

# Clean up unused resources
docker system prune -a
```

### Database Backup
```bash
# Backup database
docker-compose exec postgres pg_dump -U postgres policy_rules_db > backup_$(date +%Y%m%d).sql

# Restore database
docker-compose exec -T postgres psql -U postgres policy_rules_db < backup_20240101.sql
```

## Troubleshooting

### Services won't start
```bash
# Check logs
docker-compose logs

# Check Docker status
sudo systemctl status docker

# Check disk space
df -h
```

### Out of memory
```bash
# Check memory usage
free -h
docker stats

# Consider upgrading instance type or adding swap
sudo fallocate -l 4G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### Ollama model not downloading
```bash
# Manually pull model
docker-compose exec ollama ollama pull mistral:7b

# Check Ollama logs
docker-compose logs ollama
```

### API not accessible
```bash
# Check if API is running
curl http://localhost:8000/health

# Check security group rules in AWS Console
# Check firewall (if enabled)
sudo ufw status
```

## Production Checklist

- [ ] Changed all default passwords in `.env`
- [ ] Configured security group properly
- [ ] Set up Nginx reverse proxy
- [ ] Set up SSL certificate
- [ ] Configured systemd service for auto-restart
- [ ] Set up log rotation
- [ ] Configured database backups
- [ ] Set up monitoring/alerting
- [ ] Tested full workflow with sample document
- [ ] Documented any custom configurations

## Monitoring

### Health Check Endpoint
```bash
curl http://your-ec2-ip:8000/health
```

### Check Service Health
```bash
# All services status
docker-compose ps

# Individual service health
docker-compose exec app curl http://localhost:8000/health
```

## Cost Optimization Tips

1. **Use Spot Instances** for development/testing
2. **Reserved Instances** for production (1-year term)
3. **Right-size instance** - monitor CPU/memory usage
4. **Use EBS gp3** instead of gp2 for better price/performance
5. **Enable CloudWatch** monitoring to track usage
6. **Set up auto-scaling** if needed (requires load balancer)

## Security Best Practices

1. **Use IAM roles** instead of access keys when possible
2. **Enable VPC** for network isolation
3. **Use Security Groups** restrictively
4. **Regular updates**: `sudo apt-get update && sudo apt-get upgrade`
5. **Regular backups** of database and MinIO data
6. **Monitor logs** for suspicious activity
7. **Use strong passwords** in `.env` file
8. **Restrict SSH access** to specific IPs in security group


