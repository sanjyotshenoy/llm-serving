#!/bin/bash
#SBATCH --output="tunnel_cpu.log"  
#SBATCH --job-name="tunnel_cpu"  #### Exactly the same as in config file in laptop
#SBATCH --cpus-per-task 2  
#SBATCH --time 0-6:00:00  ### 10 hours session
#SBATCH --clusters=htc
#SBATCH --partition=htc

module load anaconda3/2025.7.0-2-python_3.11 # load the modules
module load r/4.4.0

# find open port  
PORT=$(python -c 'import socket; s=socket.socket(); s.bind(("", 0));  
print(s.getsockname()[1]); s.close()')  
scontrol update JobId="$SLURM_JOB_ID" Comment="$PORT"  
# start sshd server on the available port  
echo "Starting sshd on port $PORT"  
/usr/sbin/sshd -D -p ${PORT} -f /dev/null -h ${HOME}/.ssh/id_rsa
