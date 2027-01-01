"""Start the localhost reviewer UI, printing one reviewer token to this terminal."""
import argparse
import os
import secrets
import uvicorn


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--host',default='127.0.0.1')
    ap.add_argument('--port',type=int,default=8001)
    args=ap.parse_args()
    if args.host != '127.0.0.1':
        ap.error('Direct local dashboard must bind to 127.0.0.1')
    if len(os.environ.get('MISSIONLOCK_REVIEWER_TOKEN','')) < 24:
        os.environ['MISSIONLOCK_REVIEWER_TOKEN']=secrets.token_urlsafe(32)
    print('\nMissionLock MCP Dashboard: http://127.0.0.1:8001/mcp-dashboard',flush=True)
    print('Reviewer token (paste into the dashboard):', os.environ['MISSIONLOCK_REVIEWER_TOKEN'],flush=True)
    print('Keep this token private; do not give it to an AI Agent.\n',flush=True)
    uvicorn.run('missionlock_mcp.dashboard:app',host=args.host,port=args.port,log_level='warning')

if __name__ == '__main__':
    main()
