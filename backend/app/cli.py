import argparse,getpass
from sqlalchemy import select
from .database import make_engine,factory
from .models import User,Settings,Bed
from .services import lock_writes
from .security import hasher

def main():
    parser=argparse.ArgumentParser(description='Initialise a blank centre or create staff. No patient seed data.')
    parser.add_argument('command',choices=['init-centre','create-user'])
    parser.add_argument('--username');parser.add_argument('--name')
    parser.add_argument('--role',choices=['admin','reception','therapist','accounts'],default='admin')
    args=parser.parse_args()
    with factory(make_engine())() as db,db.begin():
        lock_writes(db)
        if args.command=='init-centre':
            if not db.get(Settings,1):db.add(Settings(id=1,data={'name':'Restore Physiotherapy & Rehab','address':'Configure centre address','phone':'Configure contact number','bedType':'Inpatient beds','bedPolicyConfirmed':False}))
            for i in range(1,21):
                key=f'B-{i:02d}'
                if not db.get(Bed,key):db.add(Bed(id=key,room='Rehab ward A' if i<=10 else 'Rehab ward B',status='Ready'))
        else:
            if not args.username or not args.name:parser.error('--username and --name are required')
            from .schemas import UserInput
            password=getpass.getpass('Password (12+ characters): ')
            if password!=getpass.getpass('Confirm password: '):raise SystemExit('Passwords differ.')
            data=UserInput(username=args.username,name=args.name,role=args.role,password=password)
            if db.scalar(select(User.id).where(User.username==data.username)):raise SystemExit('Username already exists.')
            db.add(User(username=data.username,name=data.name,role=data.role,password_hash=hasher.hash(data.password)))
    print('Completed.')
if __name__=='__main__':main()
