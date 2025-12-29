# Troubleshooting Ollama Health Issues

When you see "Ollama is unhealthy", follow these steps to diagnose and fix the issue.

## Quick Diagnosis

Run this command to check Ollama status:
```bash
docker-compose ps ollama
docker-compose logs --tail 50 ollama
```

## Common Issues and Solutions

### Issue 1: Model Not Downloaded Yet (First Time Setup)

**Symptoms:**
- Ollama container is running but healthcheck fails
- Logs show "Pulling Mistral 7B model..."
- Healthcheck times out after 120 seconds

**Solution:**
```bash
# Check if model is downloading
docker-compose logs -f ollama

# Wait for download to complete (can take 10-20 minutes)
# Or manually pull the model:
docker-compose exec ollama ollama pull mistral:7b

# Verify model is available
docker-compose exec ollama ollama list
```

**Expected Output:**
```
NAME            ID              SIZE    MODIFIED
mistral:7b      abc123...       4.1 GB  2 hours ago
```

### Issue 2: Model Download Failed

**Symptoms:**
- Logs show download errors
- Network timeout errors
- Disk space errors

**Solution:**
```bash
# Check disk space
df -h
docker system df

# Check network connectivity
docker-compose exec ollama ping -c 3 8.8.8.8

# Retry model download
docker-compose exec ollama ollama pull mistral:7b

# If download fails, try a smaller model:
docker-compose exec ollama ollama pull mistral:7b-instruct-q4_0
```

### Issue 3: Ollama Container Not Running

**Symptoms:**
- `docker-compose ps` shows Ollama as "Exited" or "Restarting"
- Container keeps crashing

**Solution:**
```bash
# Check container logs
docker-compose logs ollama

# Restart Ollama
docker-compose restart ollama

# If it keeps crashing, check system resources:
free -h  # Check memory
df -h    # Check disk space

# Try starting with more resources or restart the entire stack:
docker-compose down
docker-compose up -d ollama
```

### Issue 4: Insufficient Memory/Disk Space

**Symptoms:**
- Container exits with OOM (Out of Memory) errors
- Disk space errors in logs
- System becomes unresponsive

**Solution:**
```bash
# Check available resources
free -h
df -h

# Clean up Docker resources
docker system prune -a --volumes

# If on EC2, consider:
# 1. Upgrading instance type (t3.medium -> t3.large)
# 2. Adding swap space (see below)
# 3. Using a smaller model

# Add swap space (4GB example):
sudo fallocate -l 4G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### Issue 5: Healthcheck Timing Out

**Symptoms:**
- Healthcheck fails even though Ollama is running
- Model exists but healthcheck can't verify it

**Solution:**
```bash
# Manually test the healthcheck command
docker-compose exec ollama sh -c "ollama list | grep -q mistral:7b && echo 'Model found' || echo 'Model not found'"

# If model exists but healthcheck fails, increase timeout in docker-compose.yml:
# healthcheck:
#   start_period: 300s  # Increase from 120s to 300s

# Restart with new configuration
docker-compose up -d ollama
```

### Issue 6: Network Connectivity Issues

**Symptoms:**
- App can't connect to Ollama
- Connection refused errors
- Timeout errors

**Solution:**
```bash
# Verify Ollama is accessible from app container
docker-compose exec app curl -v http://ollama:11434/api/tags

# Check if Ollama is listening
docker-compose exec ollama netstat -tlnp | grep 11434

# Verify network configuration
docker network inspect policy-to-rules-bot_policy-rules-network

# Restart network
docker-compose down
docker-compose up -d
```

### Issue 7: Wrong Model Name

**Symptoms:**
- Healthcheck looks for wrong model
- Model exists but with different name

**Solution:**
```bash
# Check what models are available
docker-compose exec ollama ollama list

# If model name differs, update docker-compose.yml or .env:
# OLLAMA_MODEL_NAME=your-actual-model-name

# Or pull the correct model
docker-compose exec ollama ollama pull mistral:7b
```

## Step-by-Step Recovery Procedure

### Complete Reset (If Nothing Else Works)

```bash
# 1. Stop all services
docker-compose down

# 2. Remove Ollama volume (WARNING: This deletes downloaded models)
docker volume rm policy-to-rules-bot_ollama_data

# 3. Start Ollama first
docker-compose up -d ollama

# 4. Wait and monitor logs
docker-compose logs -f ollama

# 5. Once model is downloaded, start other services
docker-compose up -d
```

### Verify Everything is Working

```bash
# 1. Check all services are running
docker-compose ps

# 2. Verify Ollama health
docker-compose exec ollama ollama list
docker-compose exec ollama ollama show mistral:7b

# 3. Test API connection
docker-compose exec app curl http://ollama:11434/api/tags

# 4. Test a simple generation
docker-compose exec ollama ollama run mistral:7b "Hello, how are you?"
```

## Diagnostic Commands Reference

```bash
# Service status
docker-compose ps

# Ollama logs
docker-compose logs --tail 100 ollama
docker-compose logs -f ollama  # Follow logs

# Container health
docker inspect policy-rules-ollama | grep -A 10 Health

# Model list
docker-compose exec ollama ollama list

# Model info
docker-compose exec ollama ollama show mistral:7b

# Test API
curl http://localhost:11434/api/tags
curl http://localhost:11434/api/generate -d '{"model":"mistral:7b","prompt":"test"}'

# Resource usage
docker stats policy-rules-ollama

# Disk usage
docker system df
df -h

# Network test
docker-compose exec app ping -c 3 ollama
docker-compose exec app curl -v http://ollama:11434/api/tags
```

## Prevention Tips

1. **Ensure sufficient resources:**
   - Minimum 4GB RAM for mistral:7b
   - 10GB+ free disk space for model storage
   - Stable network connection for model download

2. **Monitor first startup:**
   - First model download can take 10-20 minutes
   - Watch logs: `docker-compose logs -f ollama`
   - Don't restart during download

3. **Use healthcheck properly:**
   - Healthcheck has 120s start_period for first download
   - Don't manually restart during this period

4. **Backup model data:**
   ```bash
   # Backup Ollama volume
   docker run --rm -v policy-to-rules-bot_ollama_data:/data -v $(pwd):/backup \
     ubuntu tar czf /backup/ollama_backup.tar.gz /data
   ```

## Still Having Issues?

If none of the above solutions work:

1. **Check system logs:**
   ```bash
   journalctl -u docker
   dmesg | tail -50
   ```

2. **Try a smaller model:**
   ```bash
   # Edit .env or docker-compose.yml
   OLLAMA_MODEL_NAME=mistral:7b-instruct-q4_0
   
   # Restart
   docker-compose up -d ollama
   ```

3. **Use alternative LLM provider:**
   - Switch to Groq (cloud-based, no local setup)
   - Edit `.env`: `LLM_PROVIDER=groq`
   - Add `GROQ_API_KEY=your-key`

4. **Check EC2 instance:**
   - Verify instance type meets requirements
   - Check CloudWatch metrics for CPU/memory
   - Review security group rules

