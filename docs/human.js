db.getSiblingDB("visitpilot").turns.find({human_required:true},{visit:1,at:1,input:1,reason:1,status:1}).sort({at:-1})
