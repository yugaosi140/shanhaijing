// 2026 官服运行时兼容层：只在浏览器配置副本做幂等修复，官方原始脚本/配置包不动。
(function(){
  'use strict';
  function installPartnerRuntime(gc){
    var cache = gc && gc.PartnerCache;
    if(!cache || !cache.prototype && typeof cache === 'function') cache = cache.prototype;
    if(!cache || typeof cache.getSkillAwaken !== 'function' || cache.__shj2026SkillAwaken) return false;
    var old = cache.getSkillAwaken;
    cache.getSkillAwaken = function(cfg){
      return cfg && typeof cfg === 'object' ? old.call(this, cfg) : undefined;
    };
    cache.__shj2026SkillAwaken = true;
    return true;
  }
  var recentInvalid = null;
  function normalizePartner(map,id){
    // Do not prune or mutate official data on a partial load. The original getter
    // is responsible for reading the official map. Return only a UI-safe projection.
    return [];
  }
  function buildOrig(map){
    var groups={};
    for(var id in map.partnerConfig||{}){ var row=map.partnerConfig[id]; if(row && row.skill_group && typeof row.skill_group==='object'){ groups[id]=JSON.parse(JSON.stringify(row.skill_group)); } }
    return {gen:GlobalVar.versionCode,groups:groups};
  }
  function installConfig(map){
    // Save original numeric group layouts BEFORE they are normalized. If the loader
    // converts numeric-keyed maps to arrays (and deletes trailing slots), restore from
    // this retained copy on repeated calls, once per real config generation.
    var store=map.__shj2026Orig;
    var storeGood=store && store.gen===GlobalVar.versionCode && !map.__shj2026OrigBroken;
    if(storeGood){
      var stg=store.groups['12102001'];
      storeGood=!!stg && Object.keys(stg).some(function(sl){return stg[sl] && Object.keys(stg[sl]).length>0;});
    }
    if(!storeGood){
      store=buildOrig(map);
      map.__shj2026Orig=store;
      try{window.__shj2026Groups=store.groups.slice();}catch(_){}
    }
    for(var id in store.groups){
      var row=map.partnerConfig[id];
      var g=row.skill_group; var staged=false;
      // A blanked/sentinel leaf must not erase the original group map. Use saved map only
      // when the existing live groups have no numeric leaves (failed conversion).
      var live=0; for(var sl in g||{}){ for(var ul in g[sl]||{}){ if(typeof g[sl][ul]==='number') {live++;break;} } }
      if(!live){ row.skill_group=JSON.parse(JSON.stringify(store.groups[id])); }
    }
    window.__shj2026NormalizePartner=function(id){return normalizePartner(map,id);};
    if(!map.fateTransformConfig) map.fateTransformConfig={};
    var skins=map.partnerSkinConfig=map.partnerSkinConfig||{};
    if(!map.fateTransformConfig || typeof map.fateTransformConfig!=='object' || Array.isArray(map.fateTransformConfig)) return true;
    for(var fid in map.fateTransformConfig){
      var fate=map.fateTransformConfig[fid];
      if(!fate||typeof fate!=='object'||!fate.parter_id||skins[fid]) continue;
      var owner=map.partnerConfig[String(fate.parter_id)];
      if(!owner||(owner.skin_group||[]).map(String).indexOf(String(fid))<0) continue;
      skins[fid]={id:Number(fid),name:owner.name||'',type:owner.orienta_ver||6,res_id:fate.res_id||owner.res_id,bust:fate.bust||owner.bust||owner.res_id,skin_id:String(fate.bust||fate.res_id||owner.res_id)+'y',h_voice:fate.h_voice||'',variation_effect:fate.variation_effect||[],variation_floor:fate.variation_floor||[],variation2_floor:fate.variation2_floor||[],variation_fight:fate.variation_fight||[],show:0};
    }
    return true;
  }
  function installPartnerVO(){
    if(!window.PartnerVO||!PartnerVO.prototype||PartnerVO.prototype.__shj2026SkillHook) return false;
    var P=PartnerVO.prototype;
    var d=Object.getOwnPropertyDescriptor(P,'skillList');
    if(!d||!d.get) return false;
    var orig=d.get;
    // Normalize only this VO's referenced cfg copy before official getter reads it.
    // Avoid mutating official whole-table data too early.
    var getcfg=Object.getOwnPropertyDescriptor(P,'getCfgByKey');
    var rawCfg=function(v,k){try{return v.getCfgByKey(k);}catch(e){return null;}};
    var rawCid=function(v){try{return v.cid;}catch(e){return null;}};
    var normalize=window.__shj2026NormalizePartner;
    var getSkill=function(){
      var v=this;
      // Read-only fallback: when an official skill leaf is missing, avoid calling
      // the unguarded original getter. Return only real, known skill records (no -1,
      // no placeholder, no invented skill); other data is left untouched.
      try { return orig.call(v); }
      catch(e) {
        if(!/skill.{0,30}unlock|unlock/i.test(String(e))) throw e;
        var out=[];
        try {
          // Use the exact official skill table config exposes for this game generation.
          var cid=rawCid(v), cfg=Config.getPartnerConfigByKey(cid);
          var g=cfg && cfg.skill_group;
          for(var slot in g||{
          }){
            var stage=g[slot];
            for(var star in stage||{}){
              var sid=stage[star];
              // For 2026 raw numeric maps, the table is source of truth. Missing ref
              // falls through to no usable record. Ordinary skill slots query
              // skillConfig; passive slots can resolve only via passiveSkillConfig.
              var passive=Number(slot)===2 || Number(slot)===4;
              var row=passive ? Config.getPassiveSkillConfigByKey(sid) : Config.getSkillConfigByKey(sid);
              if(!row || !row.id) row = (sid>=301000000 && sid<302000000) ? Config.getPassiveSkillConfigByKey(sid) : Config.getSkillConfigByKey(sid);
              if(row && row.id){
                var need=Number(row.unlock===undefined ? star : row.unlock);
                out.push({id:sid,open:Number(v.currStar||0)>=need,qual:undefined,star:need,currName:undefined,isSkin:false});
              }
            }
          }
        } catch(recoveryError) { console.warn('[2026 compat] skill projection',recoveryError); }
        console.warn('[2026 compat] skill projection',cid,out.length,String(e));
        return out;
      }
    };
    Object.defineProperty(P,'skillList',{get:getSkill,enumerable:d.enumerable,configurable:true});
    Object.defineProperty(P,'__shj2026SkillHook',{value:true,enumerable:false});
    return true;
  }
  function installActivityUrlGuard(){
    if(!window.URLManager) return false;
    var U=URLManager;
    if(U.__activityUrlGuard) return true;
    U.__activityUrlGuard=true;
    var orig=U.getPictureImgURL;
    if(orig && !U.__pictureExtensionGuard){
      U.getPictureImgURL=function(name){
        var path=orig.apply(this,arguments);
        var raw=name==null?'':String(name);
        var rm=this.resourceMap||{};
        var fields=this.getUrlVerTagWithDir('picture')||'';
        if(raw && raw.indexOf('://')<0 && raw.charAt(0)!=='/' && Object.keys(rm).length){
          var m=raw.match(/^(.*)\.(jpg|jpeg|png|webp)$/i);
          var base=m?m[1]:raw;
          var candidates=[raw,base+'.png',base+'.jpg',base+'.jpeg',base+'.webp'];
          for(var i=0;i<candidates.length;i++){
            var key='/picture'+fields+'/'+candidates[i];
            if(Object.prototype.hasOwnProperty.call(rm,key)) return '/h5/res/'+rm[key];
          }
        }
        return path;
      };
      U.__pictureExtensionGuard=true;
    }
    // Current 11101 compatibility list contains two legacy aliases. They have no
    // backing image in the 2026 official resmap: use a known local nonblank fallback.
    var origIcon=U.getActivityIconURL;
    if(!U.__missingActivityIconGuard && origIcon){
      U.getActivityIconURL=function(id){
        var k=String(id||'');
        if((k==='9910001'||k==='9920001') && this.resourceMap && !this.resourceMap['/activityicon_v37/'+k+'.png']){
          return location.origin+'/h5/httpres_shj/activityicon/9000601.png';
        }
        return origIcon.apply(this,arguments);
      };
      U.__missingActivityIconGuard=true;
    }
    return true;
  }
  function installSevenDayRuntime(){
    if(!window.SevenGoalWindow || !SevenGoalWindow.prototype) return false;
    var P=SevenGoalWindow.prototype;
    if(P.__shj2026SevenSafe) return true;
    var old=P.onClickETabbar;
    if(typeof old==='function'){
      P.onClickETabbar=function(event){
        try { return old.apply(this,arguments); }
        catch(e){
          if(!e || !/reading '1'/.test(String(e))) throw e;
          try { this.currIndex=event&&event.itemIndex!=null?event.itemIndex:0; } catch(_){}
          try { if(this.scroller&&this.scroller.viewport) this.scroller.viewport.scrollV=0; } catch(_){}
          if(this.collection&&typeof this.collection.removeAll==='function') this.collection.removeAll();
        }
      };
    }
    // Res_SingleActivity_Info arrives as MSG_31102; protobuf bypasses decodeByteArray.
    // EventCentrer is a non-DOM bus using strict reference equality for handler/caller.
    // Use a stable bound handler and a null caller; watch the decoded server payload only.
    // A row received while the window is closed can be delivered when the window opens.
    if(!window.__shj2026ActivityRows){
      window.__shj2026ActivityRows={};
      var receiveActivity=function(pkt){
        try{
          if(!pkt||!Number.isFinite(Number(pkt.id))||!Array.isArray(pkt.infos))return;
          window.__shj2026ActivityRows[String(pkt.id)]=pkt;
          var opened=ModuleManager.instance.getOpenView&&ModuleManager.instance.getOpenView(ModuleConst.SEVEN_GOAL_WINDOW);
          if(opened && Number(pkt.id)===9000301 && pkt.infos.some(function(x){return x&&x.key==='schedule';}) && typeof opened.update==='function'){
            opened.update(pkt);
          }
        }catch(e){console.warn('[2026 compat] MSG_31102',e);}
      };
      var capturedActivity=receiveActivity.bind(null);
      window.__shj2026ReceiveActivity=capturedActivity;
      // Caller must be a truthy object; the official dispatcher checks `a.caller`
      // before invoking the handler. A frozen empty owner calls the bound listener.
      EventCentrer.addEventListener('MSG_31102',capturedActivity,Object.freeze({}));
    }
    // ProxyManager is created after bootstrap ticks. Capture the decoded protocol
    // via its canonical callback registration; this is the same path as every
    // other activity, independent of EventCentrer's non-DOM caller conventions.
    if(window.BaseProxy&&BaseProxy.prototype&&typeof BaseProxy.prototype.addNetListener==='function' && !BaseProxy.prototype.__shj2026ActivityNetCapture){
      BaseProxy.prototype.__shj2026ActivityNetCapture=true;
      var rawNetListen=BaseProxy.prototype.addNetListener;
      BaseProxy.prototype.addNetListener=function(id,cb){
        if(Number(id)===31102&&typeof cb==='function'&&cb.name==='onOpenActInfo'){
          var owner=this;
          return rawNetListen.call(owner,id,function(pkt){
            try{window.__shj2026ReceiveActivity(pkt);}catch(e){console.warn('[2026 compat] 31102 dispatch',e);}
            return cb.apply(owner,arguments);
          });
        }
        return rawNetListen.apply(this,arguments);
      };
    }
    if(typeof P.update==='function' && !P.__shj2026RawInfoGuard){
      P.__shj2026RawInfoGuard=true;
      var rawUpdate=P.update;
      P.update=function(pkt){
        if(pkt && Number(pkt.id)===9000301 && Array.isArray(pkt.infos) && pkt.infos.some(function(x){return x&&x.key==='schedule';})){
          // Some 2026 upstream rows use integer ids; the local protobuf codec gives
          // identical schema values as strings. Normalize only an id copy for UI;
          // do not mutate the received object, rewards or persisted player state.
          this.goalConf=this.goalConf||Config.getSevenDayTargetConfig();
          this.dayLabels=this.dayLabels||{};
          var normalized={id:9000301,infos:pkt.infos,left_time:pkt.left_time};
          var out;
          try { out=rawUpdate.call(this,normalized); } catch(e){ console.warn('[2026 compat] native seven-day update',e); }
          if(!this.dayList || !Object.keys(this.dayList).length){
            // Last mile: original update may be prevented by nonessential visual
            // initialization (not the reward server or task config). Project the
            // already decoded current-day rows without altering their progress.
            try {
              if(this.data && Number(this.data.id)===9000301){
                // Direct normalization from the decoded response bypasses the
                // stale window-row population while preserving each official value.
                this.goalConf=this.goalConf||Config.getSevenDayTargetConfig();
                this.dayLabels=this.dayLabels||{};
                var decoded={};for(var item of pkt.infos){if(item&&item.key!=null)decoded[String(item.key)]=item.value;}
                var sched=StringUtils.strToArray(decoded.schedule||''),activeList=[];
                for(var s of sched){if(String(s[1])==='2')activeList.push(Number(s[0]));}
                var currentDay=Number(decoded.day||1);if(!(currentDay>=1&&currentDay<=7))currentDay=1;
                var rows=[];
                for(var a of StringUtils.strToArray(decoded[String(currentDay)]||'')){
                  rows.push({id:a[1],tag:a[0],config:this.goalConf[a[1]],remain:a[2],state:Number(a[3]),parms:{act_id:9000301,main_id:this.mainId}});
                }
                this.dayList=this.dayList||{};
                this.dayList[String(currentDay)]={};
                for(var row of rows){this.dayList[String(currentDay)][row.tag]=this.dayList[String(currentDay)][row.tag]||[];this.dayList[String(currentDay)][row.tag].push(row);}
                this.award={activeCfg:(this.scheConf&&this.scheConf.active)||[],id:9000301,main_id:this.mainId,active:Number(decoded.done||0),getList:activeList};
                this.currDay=currentDay;this.openDay=currentDay;this.currIndex=0;
                if(this.collection&&typeof this.collection.replaceAll==='function')this.collection.replaceAll(rows);
                else if(this.list&&this.list.dataProvider&&typeof this.list.dataProvider.replaceAll==='function')this.list.dataProvider.replaceAll(rows);
                if(this.scroller&&this.scroller.viewport)this.scroller.viewport.scrollV=0;
              }
            }catch(e){console.warn('[2026 compat] seven-day row fallback',e);}
          }
          return out;
        }
        return rawUpdate.apply(this,arguments);
      };
    }
    P.__shj2026SevenSafe=true;
    return true;
  }
  window.__shj2026InstallPartnerVO = installPartnerVO;
  window.__shj2026InstallSevenDayRuntime = installSevenDayRuntime;
  window.__shj2026InstallActivityUrlGuard = installActivityUrlGuard;
  window.__shj2026InstallConfig = installConfig;
  window.__shj2026InstallPartnerRuntime = installPartnerRuntime;
})();
