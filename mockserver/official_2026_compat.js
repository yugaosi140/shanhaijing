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
  function mergeWelfareLibao2(wc){
    if(!wc || !wc.libao || !wc.libao_2 || typeof wc.libao!=='object' || typeof wc.libao_2!=='object') return;
    var src=wc.libao, dst=wc.libao_2;
    for(var wk in src){
      if(Object.prototype.hasOwnProperty.call(src,wk) && dst[wk]==null){
        dst[wk]=src[wk];
      }
    }
    var baseCg=dst.cycle_grade_4||dst.cycle_grade_3||dst.cycle_grade_1;
    if(baseCg && typeof baseCg==='object'){
      for(var g=5;g<=6;g++){
        var cgKey='cycle_grade_'+g;
        if(!dst[cgKey]){
          var cloned=JSON.parse(JSON.stringify(baseCg));
          var gb=src.gift_bag && src.gift_bag[String(g)];
          if(gb && typeof gb==='object'){
            if(gb.type_1){
              cloned.type={};
              for(var k1 in gb.type_1){
                if(gb.type_1[k1] && gb.type_1[k1].recharge_id!=null) cloned.type[k1]={recharge_id:gb.type_1[k1].recharge_id};
              }
            }
            if(gb.type_2){
              cloned.type_2={};
              for(var k2 in gb.type_2){
                if(gb.type_2[k2] && gb.type_2[k2].recharge_id!=null) cloned.type_2[k2]={recharge_id:gb.type_2[k2].recharge_id};
              }
            }
            if(gb.one_key && gb.one_key.type_1 && gb.one_key.type_1.recharge_id!=null) cloned.one_key_buy_id=gb.one_key.type_1.recharge_id;
            if(gb.one_key && gb.one_key.type_2 && gb.one_key.type_2.recharge_id!=null) cloned.one_key_buy_id_2=gb.one_key.type_2.recharge_id;
          }
          dst[cgKey]=cloned;
        }
      }
    }
    for(var cgk=1;cgk<=6;cgk++){
      var ck='cycle_grade_'+cgk;
      if(dst[ck] && !src[ck]) src[ck]=dst[ck];
    }
  }
  function ensureServerDefaultGift(actRow){
    if(!actRow || typeof actRow!=='object') return;
    if(!actRow.server_default && Array.isArray(actRow.gift) && actRow.gift.length){
      actRow.server_default='default';
      if(!actRow['default'] || typeof actRow['default']!=='object'){
        actRow['default']={gift:actRow.gift, dec:actRow.dec||''};
      }
    }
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
    if(window.__shj2026LegacyActOverlay && typeof window.__shj2026LegacyActOverlay==='object'){
      var actsOv=map.activityConfig=map.activityConfig||{};
      var ov=window.__shj2026LegacyActOverlay;
      for(var aidOv in ov){
        if(Object.prototype.hasOwnProperty.call(ov,aidOv) && !actsOv[aidOv]){
          actsOv[aidOv]=JSON.parse(JSON.stringify(ov[aidOv]));
        }
      }
    }
    if(map.activityConfig && typeof map.activityConfig==='object'){
      var acts=map.activityConfig, rcMap=map.rechargeConfig=map.rechargeConfig||{};
      for(var aid in acts){
        if(!Object.prototype.hasOwnProperty.call(acts,aid)) continue;
        var actRow=acts[aid];
        if(!actRow || typeof actRow!=='object') continue;
        if(!actRow.label && actRow.server_default && actRow[actRow.server_default] && typeof actRow[actRow.server_default]==='object'){
          actRow.label=actRow[actRow.server_default];
        }
        ensureServerDefaultGift(actRow);
        for(var fKey in actRow){
          if(fKey!=='label' && fKey.indexOf('label_')!==0) continue;
          var lblMap=actRow[fKey];
          if(!lblMap || typeof lblMap!=='object' || Array.isArray(lblMap)) continue;
          for(var lk in lblMap){
            var lbl=lblMap[lk];
            if(!lbl || lbl.recharge_id==null || lbl.current_price==null) continue;
            var rid=String(lbl.recharge_id);
            if(!rcMap[rid]){
              rcMap[rid]={
                id:Number(lbl.recharge_id),
                money:Number(lbl.current_price),
                money_wx:Number(lbl.current_price),
                buy_time:Number(lbl.limit||1),
                props:Array.isArray(lbl.award)?JSON.parse(JSON.stringify(lbl.award)):[],
                name:lbl.dec||actRow.name||'超值礼包',
                goods_name:lbl.dec||actRow.name||'超值礼包',
                goods_count:1
              };
            } else {
              if(!rcMap[rid].goods_name) rcMap[rid].goods_name=lbl.dec||actRow.name||rcMap[rid].name||'超值礼包';
              if(!rcMap[rid].goods_count) rcMap[rid].goods_count=1;
            }
          }
        }
      }
      var ardRow=acts.activity_red_dot, rdMap=map.redDotConfig;
      if(ardRow && typeof ardRow==='object' && rdMap && typeof rdMap==='object'){
        for(var ardAct in ardRow){
          var rdId=String(ardRow[ardAct]);
          if(!rdId || rdMap[rdId]) continue;
          var parentId='', pRow=null;
          for(var plen=rdId.length-1;plen>=3;plen--){
            var cand=rdId.slice(0,plen);
            if(rdMap[cand]){ parentId=cand; pRow=rdMap[cand]; break; }
          }
          rdMap[rdId]={id:Number(rdId),parent:parentId?Number(parentId):0,module:(pRow&&pRow.module)||0};
        }
      }
      var effAlias={
        '500001459_mc':'8240099_mc',
        '500001460_mc':'8240098_mc',
        '500001511_mc':'8240099_mc',
        '500001512_mc':'8240098_mc',
        '500001449_db':'500001270_db',
        '500001450_db':'500001270_db',
        '500001451_db':'500001270_db',
        '500001508_db':'500001270_db',
        '500001509_db':'500001270_db',
        '500001510_db':'500001270_db'
      };
      if(Array.isArray(acts.activity_left_bottom)){
        for(var albi=0;albi<acts.activity_left_bottom.length;albi++){
          var albRow=acts.activity_left_bottom[albi];
          if(albRow && albRow.effect && Object.prototype.hasOwnProperty.call(effAlias,String(albRow.effect))){
            albRow.effect=effAlias[String(albRow.effect)];
          }
        }
      }
      var annivIds=['8250099','8260099'];
      for(var ani=0;ani<annivIds.length;ani++){
        var anRow=acts[annivIds[ani]];
        if(anRow && anRow.effect && typeof anRow.effect==='object'){
          for(var ek in anRow.effect){
            var ev=String(anRow.effect[ek]);
            if(Object.prototype.hasOwnProperty.call(effAlias,ev)) anRow.effect[ek]=effAlias[ev];
          }
        }
      }
      var annivCfgs=[map.Anniversary5Config, map.Anniversary6Config];
      var anEffs=['500001265_db','500001266_db','500001267_db','500001268_db','500001269_db'];
      var anIcons=['zn4jz_1.png','zn4jz_2.png','zn4jz_3.png','zn4jz_4.png','zn4jz_5.png'];
      var anTitles=['znbt_824009801.png','znbt_824009802.png','znbt_824009803.png','znbt_824009804.png','znbt_824009805.png'];
      for(var aci=0;aci<annivCfgs.length;aci++){
        var ac=annivCfgs[aci];
        if(!ac || typeof ac!=='object') continue;
        if(ac.picture==='bj_8250099.jpg' || ac.picture==='bj_8260099.jpg') ac.picture='bj_8240099.jpg';
        if(Array.isArray(ac.effect_bg)){
          for(var ebi=0;ebi<ac.effect_bg.length;ebi++){
            if(ac.effect_bg[ebi]==='500001500_db') ac.effect_bg[ebi]='500001146_db';
          }
        }
        for(var acKey in ac){
          var sceneMap=ac[acKey];
          if(!sceneMap || typeof sceneMap!=='object' || Array.isArray(sceneMap)) continue;
          for(var skKey in sceneMap){
            var item=sceneMap[skKey];
            if(!item || typeof item!=='object') continue;
            var slotIdx=Math.abs(parseInt(skKey,10)||0)%5;
            if(item.effect && /^500001(?:46[0-5]|50[0-6])_db$/.test(String(item.effect))){
              item.effect=anEffs[slotIdx];
            }
            if(item.icon && /^zn[56]jz_/.test(String(item.icon))){
              item.icon=anIcons[slotIdx];
            }
            if(item.title_p && /^[56]znbt_/.test(String(item.title_p))){
              item.title_p=anTitles[slotIdx];
            }
          }
        }
      }
    }
    var tplSrc510=map.propConfig && (map.propConfig['201600500']||map.propConfig['201600501']);
    if(map.propConfig && !map.propConfig['900000000'] && tplSrc510){
      var tpl510=JSON.parse(JSON.stringify(tplSrc510));
      tpl510.id=900000000;
      tpl510.name='心愿法阵碎片';
      tpl510.icon=tplSrc510.icon||tplSrc510.id||201600500;
      map.propConfig['900000000']=tpl510;
    }
    if(map.activityConfig && map.activityConfig['9000031']){
      var rcTbl90=map.rechargeConfig=map.rechargeConfig||{};
      if(!rcTbl90['9000031']){
        var a31=map.activityConfig['9000031'], src32=rcTbl90['9000032']||{};
        rcTbl90['9000031']={
          id:9000031,
          name:a31.name||src32.name||'超值首充',
          icon:src32.icon||25,
          money:Number(src32.money!=null?src32.money:6),
          money_wx:Number(src32.money_wx!=null?src32.money_wx:6),
          award:0,
          buy_time:1,
          activity:1,
          props:Array.isArray(a31.award)?JSON.parse(JSON.stringify(a31.award)):(src32.props||[]),
          goods_name:a31.name||src32.goods_name||'超值首充',
          goods_count:1,
          goods_type:src32.goods_type||'超值首充'
        };
      }
    }
    // Wave 8 KaoGu (4500100/4500101 -> Act4500100Config, 4500702 -> Act4500200Config):
    // backfill missing runtime keys on config/shovel/level and mirror Act4500200Config into Act4500100Config.
    var kgSrc=map.Act4500200Config;
    if(kgSrc && typeof kgSrc==='object'){
      if(!kgSrc.config || typeof kgSrc.config!=='object') kgSrc.config={activity_id:4500702};
      if(!kgSrc.shovel && kgSrc.act4500702_shovel) kgSrc.shovel=kgSrc.act4500702_shovel;
      if(!kgSrc.level && kgSrc.act4500702_level) kgSrc.level=kgSrc.act4500702_level;
      if(kgSrc.shovel && typeof kgSrc.shovel==='object'){
        var hasInitShovel=false, firstShovel=null;
        for(var sk in kgSrc.shovel){
          if(!firstShovel) firstShovel=kgSrc.shovel[sk];
          if(kgSrc.shovel[sk] && kgSrc.shovel[sk].shovel_initial===1) hasInitShovel=true;
        }
        if(!hasInitShovel){
          var starter=kgSrc.shovel['203002330']||firstShovel;
          if(starter && typeof starter==='object') starter.shovel_initial=1;
        }
      }
      var kgSubAliases={
        act4500101_config:'act4500702_config',
        act4500202_config:'act4500702_config',
        act4500101_ranking:'act4500202_ranking',
        act4500702_ranking:'act4500202_ranking',
        act4500301_config:'act4500302_config',
        act4500301_rafterToken:'act4500302_rafterToken',
        act4500401_config:'act4500402_config',
        act4500401_mall:'act4500402_mall',
        act4500501_config:'act4500502_config',
        act4500501_exchange:'act4500502_exchange'
      };
      for(var ksa in kgSubAliases){
        if(!kgSrc[ksa] && kgSrc[kgSubAliases[ksa]]) kgSrc[ksa]=kgSrc[kgSubAliases[ksa]];
      }
      var kgMirrorNames=['Act4500100Config','act45001XXConfig','act45007XXConfig','act45002XXConfig','act45003XXConfig','act45004XXConfig','act45005XXConfig'];
      for(var kmi=0;kmi<kgMirrorNames.length;kmi++){
        var mName=kgMirrorNames[kmi];
        if(!map[mName] || typeof map[mName]!=='object') map[mName]={};
        for(var kk in kgSrc){
          if(Object.prototype.hasOwnProperty.call(kgSrc,kk) && map[mName][kk]==null){
            map[mName][kk]=kgSrc[kk];
          }
        }
      }
    }
    var kgTables=[map.Act4500200Config, map.Act4500100Config, map.act45001XXConfig, map.act45007XXConfig, map.act45002XXConfig];
    for(var kgi=0;kgi<kgTables.length;kgi++){
      var kgTbl=kgTables[kgi];
      if(kgTbl && kgTbl.config && typeof kgTbl.config==='object'){
        var kgc=kgTbl.config;
        if(kgc.activity_id==null) kgc.activity_id=4500702;
        if(!Array.isArray(kgc.send_num) || kgc.send_num.length<2) kgc.send_num=[1,1];
        if(!Array.isArray(kgc.pl_recover_cost) || kgc.pl_recover_cost.length<2) kgc.pl_recover_cost=[203002307,1];
        if(kgc.pl_initial==null) kgc.pl_initial=100;
        if(kgc.pl_deduct_1==null) kgc.pl_deduct_1=10;
        if(kgc.pl_scale==null) kgc.pl_scale=10;
        if(kgc.start_time==null) kgc.start_time=0;
        if(kgc.end_time==null) kgc.end_time=86400;
        if(kgc.location_num==null) kgc.location_num=6;
        if(!kgc.partner_add || typeof kgc.partner_add!=='object') kgc.partner_add={};
      }
    }
    var sqSrc=map.Act4200101Config;
    if(sqSrc && typeof sqSrc==='object'){
      var sqAliases={
        act4200301_config:'act4200302_config',
        act4200301_hurtAward:'act4200302_hurtAward',
        act4200301_ranking:'act4200302_ranking'
      };
      for(var sqa in sqAliases){
        if(!sqSrc[sqa] && sqSrc[sqAliases[sqa]]) sqSrc[sqa]=sqSrc[sqAliases[sqa]];
      }
      var sqMirrors=['act42003XXConfig','act42001XXConfig','Act4200100Config'];
      for(var smi=0;smi<sqMirrors.length;smi++){
        var smName=sqMirrors[smi];
        if(!map[smName] || typeof map[smName]!=='object') map[smName]={};
        for(var sk2 in sqSrc){
          if(Object.prototype.hasOwnProperty.call(sqSrc,sk2) && map[smName][sk2]==null){
            map[smName][sk2]=sqSrc[sk2];
          }
        }
      }
    }
    if(map.partnerConfig && !map.partnerConfig['12051305'] && map.partnerConfig['12051405']){
      var tpl13=JSON.parse(JSON.stringify(map.partnerConfig['12051405']));
      tpl13.id=12051305;
      tpl13.name='因陀罗';
      map.partnerConfig['12051305']=tpl13;
    }
    mergeWelfareLibao2(map.welfareConfig);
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
  var mcEffectAlias={'500000033':'500001044','12649722_appear21_stand':'8240099','12649722_appear22_stand':'8240099','12649722_appear23_stand':'8240099','12649722_full_stand':'8240099','500001440':'500001401','500001441':'500001401','500001459':'8240099','500001460':'8240098','500001461':'8240099','500001464':'8240099','500001496':'500001044','500001497':'500001044','500001498':'500001044','500001499':'500001044','500001507':'8240099','500001511':'8240099','500001512':'8240098','500001435':'500001044','500001515':'500001044','500001516':'500001044'};
  var dbEffectAlias={'29560300':'29560200','500001402':'500001400','500001409':'500001400','500001410':'500001400','500001411':'500001400','500001434':'500001400','500001420':'500001044','500001421':'500001044','500001449':'500001270','500001450':'500001270','500001451':'500001270','500001508':'500001270','500001509':'500001270','500001510':'500001270','500001500':'500001146','500001460':'500001265','500001461':'500001266','500001462':'500001267','500001463':'500001268','500001464':'500001269','500001465':'500001265','500001501':'500001265','500001502':'500001266','500001503':'500001267','500001504':'500001268','500001505':'500001269','500001506':'500001265','500001415':'500001044','500001442':'500001044','500001444':'500001044','500001447':'500001044','500001448':'500001044','500001467':'500001044','500001468':'500001044','500001471':'500001330','500001478':'500001044','500001480':'500001044'};
  var wave22ModelAlias={'13070401':'13070301','12021021':'12021005','12649521':'12649501','12649721':'12649701','12659501':'12659901','12659521':'12659921','12669901':'12659901','12070002':'12070001','12070003':'12070001','12070004':'12070001','12070101':'12070001','12070102':'12070001','12070103':'12070001','12070104':'12070001','12070201':'12070001','12070202':'12070001','12070203':'12070001','12070204':'12070001'};
  var wave22NameAlias={'name_13070401':'name_13070301','name_29560300':'name_29560200'};
  var wave22FullAlias={'29560300_f':'29560200_f','12021021_f':'12021005_f','12649521_f':'12649501_f','12649721_f':'12649701_f','12659501_f':'12659901_f','12659521_f':'12659921_f','12669901_f':'12659901_f','12070001_f':'12021005_f','12070002_f':'12021005_f','12070003_f':'12021005_f','12070004_f':'12021005_f','12070101_f':'12021005_f','12070102_f':'12021005_f','12070103_f':'12021005_f','12070104_f':'12021005_f','12070201_f':'12021005_f','12070202_f':'12021005_f','12070203_f':'12021005_f','12070204_f':'12021005_f'};
  function resolveEffectName(raw, kind){
    if(raw==null) return raw;
    var s=String(raw);
    if(kind==='db'){
      var dbStem=s.replace(/_db$/i,'');
      return Object.prototype.hasOwnProperty.call(dbEffectAlias,dbStem) ? (/_db$/i.test(s)?dbEffectAlias[dbStem]+'_db':dbEffectAlias[dbStem]) : raw;
    }
    if(kind==='mc'){
      var mcStem=s.replace(/_mc$/i,'');
      return Object.prototype.hasOwnProperty.call(mcEffectAlias,mcStem) ? (/_mc$/i.test(s)?mcEffectAlias[mcStem]+'_mc':mcEffectAlias[mcStem]) : raw;
    }
    if(/_db$/i.test(s)){
      var stemD=s.replace(/_db$/i,'');
      return Object.prototype.hasOwnProperty.call(dbEffectAlias,stemD) ? dbEffectAlias[stemD]+'_db' : raw;
    }
    if(/_mc$/i.test(s)){
      var stemM=s.replace(/_mc$/i,'');
      return Object.prototype.hasOwnProperty.call(mcEffectAlias,stemM) ? mcEffectAlias[stemM]+'_mc' : raw;
    }
    if(Object.prototype.hasOwnProperty.call(mcEffectAlias,s)) return mcEffectAlias[s];
    return raw;
  }
  function installDisplayEffectGuard(){
    if(!window.DisplayUtils) return false;
    var D=DisplayUtils;
    if(D.__shj2026EffectAliasGuard) return true;
    var wrapEffectFn=function(fnName, kind){
      var origFn=D[fnName];
      if(typeof origFn!=='function') return;
      D[fnName]=function(effId){
        var mapped=resolveEffectName(effId,kind);
        if(mapped!==effId){
          var args=Array.prototype.slice.call(arguments);
          args[0]=mapped;
          return origFn.apply(this,args);
        }
        return origFn.apply(this,arguments);
      };
    };
    wrapEffectFn('newEffect','auto');
    wrapEffectFn('newDbSprite','db');
    wrapEffectFn('newMcSprite','mc');
    D.__shj2026EffectAliasGuard=true;
    return true;
  }
  function installActivityUrlGuard(){
    if(!window.URLManager) return false;
    var U=URLManager;
    if(U.__activityUrlGuard) return true;
    U.__activityUrlGuard=true;
    function md5Base(){
      return (window.GlobalVar && GlobalVar.httpresMd5URL) ? GlobalVar.httpresMd5URL : '/h5/res/';
    }
    function httpresBase(){
      return (window.GlobalVar && GlobalVar.httpresURL) ? GlobalVar.httpresURL : (location.origin + '/h5/httpres_shj/');
    }
    function lookupResmapWithExts(rm, dirPath, rawName, defaultExt){
      if(!rm || !rawName) return null;
      var m=rawName.match(/^(.*)\.(jpg|jpeg|png|webp|gif)$/i);
      var base=m?m[1]:rawName;
      var reqExt=(defaultExt||'png').toLowerCase();
      var exact=m?rawName:(rawName+'.'+reqExt);
      var candidates=[exact,base+'.png',base+'.jpg',base+'.jpeg',base+'.webp'];
      for(var i=0;i<candidates.length;i++){
        var cand=candidates[i];
        if(i>0 && cand===exact) continue;
        var key=dirPath+'/'+cand;
        if(Object.prototype.hasOwnProperty.call(rm,key)) return md5Base()+rm[key];
      }
      return null;
    }
    var origMd5=U.getMd5ResourceUrl;
    if(origMd5 && !U.__md5ExtensionGuard){
      U.getMd5ResourceUrl=function(path){
        var rm=this.resourceMap||{};
        if(path && Object.keys(rm).length){
          if(Object.prototype.hasOwnProperty.call(rm,path)) return md5Base()+rm[path];
          var m=String(path).match(/^(.*)\.(jpg|jpeg|png|webp)$/i);
          if(m){
            var exts=['.png','.jpg','.jpeg','.webp'];
            for(var i=0;i<exts.length;i++){
              var alt=m[1]+exts[i];
              if(alt!==path && Object.prototype.hasOwnProperty.call(rm,alt)) return md5Base()+rm[alt];
            }
          }
          var im=String(path).match(/^(\/itemicon[^/]*\/)(\d+)(_icon)?\.png$/i);
          if(im){
            var itemAlt=im[1]+im[2]+(im[3]?'':'_icon')+'.png';
            if(Object.prototype.hasOwnProperty.call(rm,itemAlt)) return md5Base()+rm[itemAlt];
            var itemAlias={'212149521':'212149921','212159521':'212149921','203001199':'203001195','202000405':'202000400','202000406':'202000400','202000407':'202000400','202000408':'202000400','202000409':'202000400'};
            if(Object.prototype.hasOwnProperty.call(itemAlias,im[2])){
              var aliasStem=itemAlias[im[2]];
              var aliasPath1=im[1]+aliasStem+(im[3]||'')+'.png';
              var aliasPath2=im[1]+aliasStem+'.png';
              if(Object.prototype.hasOwnProperty.call(rm,aliasPath1)) return md5Base()+rm[aliasPath1];
              if(Object.prototype.hasOwnProperty.call(rm,aliasPath2)) return md5Base()+rm[aliasPath2];
            }
          }
          var rmMatch=String(path).match(/^(\/roleicon[^/]*\/)12659501_1\.png$/i);
          if(rmMatch){
            var roleAlt=rmMatch[1]+'12659901_1.png';
            if(Object.prototype.hasOwnProperty.call(rm,roleAlt)) return md5Base()+rm[roleAlt];
          }
          var effMd5Match=String(path).match(/^\/(effect2?)\/(500001\d{3})([^/]*)$/i);
          if(effMd5Match){
            var effDir=effMd5Match[1].toLowerCase(), effId=effMd5Match[2], effTail=effMd5Match[3];
            var effRep=(effDir==='effect2'?mcEffectAlias[effId]:dbEffectAlias[effId]);
            if(effRep){
              var effAlt='/'+effDir+'/'+effRep+effTail;
              if(Object.prototype.hasOwnProperty.call(rm,effAlt)) return md5Base()+rm[effAlt];
            }
          }
          var actMd5Match=String(path).match(/^\/action2\/(1800[235]011)(?:_v\d+)?\/(1800[235]011)(.*)$/i);
          if(actMd5Match){
            var actAlt='/action2/18001011_v1/18001011'+actMd5Match[3];
            if(Object.prototype.hasOwnProperty.call(rm,actAlt)) return md5Base()+rm[actAlt];
          }
          var fetMd5Match=String(path).match(/^\/picture[^/]*\/pic_(292030[1-5])\.png$/i);
          if(fetMd5Match){
            var fetStem=fetMd5Match[1]==='2920305'?'2920304':fetMd5Match[1];
            var fetAlt='/artifact_v8/sq_soul_'+fetStem+'.png';
            if(Object.prototype.hasOwnProperty.call(rm,fetAlt)) return md5Base()+rm[fetAlt];
          }
          var skMd5Match=String(path).match(/^\/skillicon([^/]*)\/(306[235]011\d0)(_gray)?\.png$/i);
          if(skMd5Match){
            var skAlt='/skillicon'+skMd5Match[1]+'/306101110'+(skMd5Match[3]||'')+'.png';
            if(Object.prototype.hasOwnProperty.call(rm,skAlt)) return md5Base()+rm[skAlt];
          }
          var egMd5Match=String(path).match(/^\/picture([^/]*)\/energy_gift[123]\.png$/i);
          if(egMd5Match){
            var egAlt='/picture'+egMd5Match[1]+'/timegift_01.jpg';
            if(Object.prototype.hasOwnProperty.call(rm,egAlt)) return md5Base()+rm[egAlt];
          }
          var fbMd5Match=String(path).match(/^(\/fullbodyicon[^/]*\/)(name_(?:13070401|29560300)|[0-9]+_f)\.(png|jpg|jpeg)$/i);
          if(fbMd5Match){
            var fbRaw=fbMd5Match[2];
            var fbRep=wave22NameAlias[fbRaw]||wave22FullAlias[fbRaw];
            if(fbRep){
              var fbExt=wave22NameAlias[fbRaw]?'png':'jpg';
              var fbAlt=fbMd5Match[1]+fbRep+'.'+fbExt;
              if(Object.prototype.hasOwnProperty.call(rm,fbAlt)) return md5Base()+rm[fbAlt];
            }
          }
          var w22CardAlias={'13070401':'13070301','29560300':'29560200','297010100':'290010100','297010200':'290010200','297010300':'290010300','297010400':'290020100','297020300':'290020200','297030300':'290030300'};
          var w22Card=String(path).match(/^(\/card[^/]*\/)([0-9]+)((?:_[a-z]+)?\.png)$/i);
          if(w22Card && Object.prototype.hasOwnProperty.call(w22CardAlias,w22Card[2])){
            var cardAlt=w22Card[1]+w22CardAlias[w22Card[2]]+w22Card[3];
            if(Object.prototype.hasOwnProperty.call(rm,cardAlt)) return md5Base()+rm[cardAlt];
          }
          var w22PIcon=String(path).match(/^(\/partnericon[^/]*\/)(12659501|12669901)((?:_[a-z]+)?\.png)$/i);
          if(w22PIcon){
            var pIconAlt=w22PIcon[1]+'12659901'+w22PIcon[3];
            if(Object.prototype.hasOwnProperty.call(rm,pIconAlt)) return md5Base()+rm[pIconAlt];
          }
          var w22Skin=String(path).match(/^(\/skincard[^/]*\/)(16049750101|16049550101|16059550101)((?:_[a-z]+)?\.png)$/i);
          if(w22Skin){
            var skinRep={'16049750101':'16049950101','16049550101':'16049950101','16059550101':'16059950101'}[w22Skin[2]];
            var skinAlt=w22Skin[1]+skinRep+w22Skin[3];
            if(Object.prototype.hasOwnProperty.call(rm,skinAlt)) return md5Base()+rm[skinAlt];
          }
          var w22Act2=String(path).match(/^\/action2\/([0-9]+)(?:_v\d+)?\/\1(.*)$/i);
          if(w22Act2 && Object.prototype.hasOwnProperty.call(wave22ModelAlias,w22Act2[1])){
            var mRep=wave22ModelAlias[w22Act2[1]];
            var mVer=this.getUrlVerTagWithItemName ? (this.getUrlVerTagWithItemName('action2/'+mRep)||'') : '';
            var mAlt='/action2/'+mRep+mVer+'/'+mRep+w22Act2[2];
            if(Object.prototype.hasOwnProperty.call(rm,mAlt)) return md5Base()+rm[mAlt];
          }
          var w22Act1=String(path).match(/^\/action\/29560300(?:_v\d+)?\/29560300(.*)$/i);
          if(w22Act1){
            var dbAlt='/action/29560200/29560200'+w22Act1[1];
            if(Object.prototype.hasOwnProperty.call(rm,dbAlt)) return md5Base()+rm[dbAlt];
          }
        }
        return origMd5.apply(this,arguments);
      };
      U.__md5ExtensionGuard=true;
    }
    var orig=U.getPictureImgURL;
    // Legacy Wave 3 placeholder background IDs absent from 2026 official resmap and httpres_cache;
    // map to official default activity background bj_3000000.jpg.
    var legacyBgAlias={
      'bj_3000100':'bj_3000000.jpg',
      'bj_3000101':'bj_3000000.jpg',
      'bj_30001011':'bj_3000000.jpg',
      'bj_3000103':'bj_3000000.jpg',
      'bj_3000104':'bj_3000000.jpg',
      'bj_3000105':'bj_3000000.jpg',
      'bj_3000106':'bj_3000000.jpg',
      'bj_4105210':'bj_4105102.png',
      'bj_4105211':'bj_4105102.png',
      'bj_9001707_6':'bj_3000000.jpg',
      'bj_4017807':'bj_3000000.jpg',
      'bj_4017808':'bj_3000000.jpg',
      'bj_4017915':'bj_3000000.jpg',
      'bg_4017915':'bj_3000000.jpg',
      'bj_40187251':'bj_3000000.jpg',
      'bj_4018727':'bj_3000000.jpg',
      'bj_4018732':'bj_3000000.jpg',
      'bj_4018734':'bj_3000000.jpg',
      'bj_4114810':'bj_3000000.jpg',
      'bj_4114811':'bj_3000000.jpg',
      'bj_8912113':'bj_3000000.jpg',
      'sfbj_11':'sfbj_1.png',
      'xszmsp_9012201':'hf_9012201.png',
      'hf_9022301':'hf_9012201.png',
      'bj_409076705':'bj_409076704.png',
      'bj_8014810':'bj_8014809.jpg',
      'bj_8240402':'8240401.png',
      'p_icon_203001099':'p_icon_200001099.png',
      '8260099_1':'bj_824009901.png',
      '8260099_2':'bj_824009902.png',
      '8260099_3':'bj_824009903.png',
      '8260099_4':'bj_824009901.png',
      '8260099_5':'bj_824009902.png',
      '8260099_6':'bj_824009903.png',
      '8250099_1':'bj_824009901.png',
      '8250099_2':'bj_824009902.png',
      '8250099_3':'bj_824009903.png',
      '8250099_4':'bj_824009901.png',
      '8250099_5':'bj_824009902.png',
      'bj_8091001':'bj_3000000.jpg',
      'bj_3000108':'bj_3000000.jpg',
      'bj_3008001':'bj_3000000.jpg',
      'bj_8012956':'bj_3000000.jpg',
      'bj_9900124':'bj_3000000.jpg',
      'bg_5016001':'bj_3000000.jpg',
      'bj_4501002':'bj_3000000.jpg',
      'bj_8990002':'hf_8990002.png',
      'bj_9900210_3':'bj_9900210.jpg',
      'bj_8261001':'bj_8241001.jpg',
      'bj_8261201':'bj_8241201.jpg',
      'bj_8902203':'bj_8902201.jpg',
      'bj_8250099':'bj_8240099.jpg',
      'bj_8260099':'bj_8240099.jpg',
      'bj_409086704':'bj_409076704.png',
      'bj_409086705':'bj_409076704.png',
      'bj_41086251':'bj_4108605.jpg',
      'bj_4108627':'bj_4108605.jpg',
      'bj_4108632':'bj_4108605.jpg',
      'bj_4108634':'bj_4108605.jpg',
      'bj_4108650':'bj_4108605.jpg',
      'bj_4108906':'bj_4108902.jpg',
      'hf_9003212':'hf_9003210.jpg',
      'hf_3000601':'hf_9010601.png',
      'hf_9010201':'hf_9010601.png',
      'hf_9010301':'hf_9010601.png',
      'hf_9010302':'hf_9010601.png',
      'hf_9022501':'hf_9010601.png',
      'hf_9022701':'hf_9010601.png',
      'hf_8012101':'hf_8012001.png',
      'bg_4101802':'bg_4101892.png',
      'bg_4101803':'bg_4101892.png',
      'bg_4101806':'bg_4101892.png',
      'bg_4101807':'bg_4101892.png',
      'di_4108625':'di_4108692.png',
      'di_4108627':'di_4108692.png',
      'di_4108632':'di_4108692.png',
      'di_4108634':'di_4108692.png',
      'di_4108650':'di_4108692.png',
      'energy_gift1':'timegift_01.jpg',
      'energy_gift2':'timegift_01.jpg',
      'energy_gift3':'timegift_01.jpg'
    };
    if(orig && !U.__pictureExtensionGuard){
      U.getPictureImgURL=function(name,ext){
        if(!name) return null;
        if(Array.isArray(name)){
          name=name[0];
          if(!name) return null;
        }
        var raw=String(name).trim();
        if(!raw) return null;
        var rm=this.resourceMap||{};
        var fields=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('picture')||'') : '';
        if(raw.indexOf(',')>=0 && !Object.prototype.hasOwnProperty.call(rm,'/picture'+fields+'/'+raw)){
          raw=raw.split(',')[0].trim();
          if(!raw) return null;
        }
        if(raw.indexOf('://')>=0 || raw.charAt(0)==='/') return raw;
        if(window.RES && typeof RES.hasRes==='function' && RES.hasRes(raw)) return raw;
        if(this.isInLocal && this.isInLocal('picture/'+raw)) return orig.call(this,raw,ext);
        var hasRm=Object.keys(rm).length>0;
        if(hasRm){
          var hit=lookupResmapWithExts(rm,'/picture'+fields,raw,ext||'png');
          if(hit) return hit;
          var stem=raw.replace(/\.(jpg|jpeg|png|webp|gif)$/i,'');
          if(stem==='op_82609011' && window.RES && typeof RES.hasRes==='function' && RES.hasRes('qfsh_btn_open')) return 'qfsh_btn_open';
          if(stem==='cl_82609011' && window.RES && typeof RES.hasRes==='function' && RES.hasRes('qfsh_btn_close')) return 'qfsh_btn_close';
          var bxM=stem.match(/^([cgz]bx)_0[13]$/);
          if(bxM) return httpresBase()+'picture/'+bxM[1]+'_01.png';
          if(Object.prototype.hasOwnProperty.call(legacyBgAlias,stem)){
            var aliasKey='/picture'+fields+'/'+legacyBgAlias[stem];
            if(Object.prototype.hasOwnProperty.call(rm,aliasKey)) return md5Base()+rm[aliasKey];
          }
          var fallbackBg=null;
          var znM=stem.match(/^[56]znbt_(\d+)$/);
          var yssfM=stem.match(/^(sfbj|yssf)_(\d+)$/);
          if(znM){
            fallbackBg='znbt_82400980'+(((Math.abs(parseInt(znM[1],10)||1)-1)%5)+1)+'.png';
          } else if(yssfM){
            fallbackBg=yssfM[1]+'_'+(((Math.abs(parseInt(yssfM[2],10)||1)-1)%7)+1)+'.png';
          } else if(stem==='op_82609011'||stem==='cl_82609011'){
            fallbackBg='bj_3000000.jpg';
          } else if(/^(?:bj_(?:4060[12]|40988|4100[4-8]|4101[1-8]|4103[56]|41087|4109[2-6]|411[345]|420|421|7140|8250|8260))/.test(stem)){
            fallbackBg='bj_3000000.jpg';
          } else if(/^(?:xsrw_|xssc_|xssx_|xsqd_|thlb_|mrth_|xszmsp_)(?:901|902)/.test(stem)){
            fallbackBg='hf_9010601.png';
          }
          if(fallbackBg){
            var fbKey='/picture'+fields+'/'+fallbackBg;
            if(Object.prototype.hasOwnProperty.call(rm,fbKey)) return md5Base()+rm[fbKey];
          }
          var m=raw.match(/^(.*)\.(jpg|jpeg|png|webp|gif)$/i);
          var exact=m?raw:(raw+'.'+((ext||'png').toLowerCase()));
          if(/^pic_292030[1-5]$/i.test(stem)){
            var dsSoulId=stem==='pic_2920305'?'2920304':stem.slice(4);
            var dsSoulKey='/artifact_v8/sq_soul_'+dsSoulId+'.png';
            if(Object.prototype.hasOwnProperty.call(rm,dsSoulKey)) return md5Base()+rm[dsSoulKey];
          }
          if(/^xianmai_(\d+)$/i.test(stem)){
            var xmClamp=Math.max(1,Math.min(5,parseInt(stem.slice(8),10)||1));
            var xmKey='/picture'+fields+'/xianmai_'+xmClamp+'.png';
            if(Object.prototype.hasOwnProperty.call(rm,xmKey)) return md5Base()+rm[xmKey];
          }
          return httpresBase()+'picture'+fields+'/'+exact;
        }
        return orig.apply(this,arguments);
      };
      U.__pictureExtensionGuard=true;
    }
    // Current 11101 compatibility list contains legacy menu aliases (9910001/9920001) absent from
    // 2026 official resmap; route to local httpres_cache icons (server falls back to 9000601.png if absent).
    var origIcon=U.getActivityIconURL;
    if(!U.__missingActivityIconGuard && origIcon){
      U.getActivityIconURL=function(id,ext){
        var k=id==null?'':String(id);
        var sfx=ext==null?'':String(ext);
        var rm=this.resourceMap||{};
        var fields=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('activityicon')||'') : '';
        if(k && Object.keys(rm).length){
          var keys=['/activityicon'+fields+'/'+k+sfx+'.png','/activityicon'+fields+'/'+k+sfx+'.jpg'];
          if(sfx) keys.push('/activityicon'+fields+'/'+k+'.png');
          for(var i=0;i<keys.length;i++){
            if(Object.prototype.hasOwnProperty.call(rm,keys[i])) return md5Base()+rm[keys[i]];
          }
          var legacyIconAlias={'9000031_ts':'9000031.png','8020101':'8020100.png','8020201':'8020100.png','8020301':'8020100.png','8020401':'8020100.png','8240402':'8240401.png','8091001':'8090101.png','8800002':'8800003.png','9003212':'9003211.png','9003153':'9003152.png','8261201':'8241201.png','4108625':'4108605.png','4108627':'4108605.png','4108632':'4108605.png','4108634':'4108605.png','4108650':'4108605.png','8900201':'9000601.png','9000781':'9000601.png','8912113':'9000601.png'};
          if(Object.prototype.hasOwnProperty.call(legacyIconAlias,k)){
            var iconAliasKey='/activityicon'+fields+'/'+legacyIconAlias[k];
            if(Object.prototype.hasOwnProperty.call(rm,iconAliasKey)) return md5Base()+rm[iconAliasKey];
          }
          if(/^(?:40187|40988|4100[4-8]|4101[1-8]|4103[56]|41087|411[345]|8012956)/.test(k)){
            var genIconKey='/activityicon'+fields+'/9000601.png';
            if(Object.prototype.hasOwnProperty.call(rm,genIconKey)) return md5Base()+rm[genIconKey];
          }
          if(k==='9910001'||k==='9920001'){
            return httpresBase()+'activityicon/'+k+'.png';
          }
          return httpresBase()+'activityicon'+fields+'/'+k+sfx+'.png';
        }
        return origIcon.apply(this,arguments);
      };
      U.__missingActivityIconGuard=true;
    }
    var origMcEff=U.getMcEffectURL;
    if(origMcEff && !U.__mcEffectAliasGuard){
      U.getMcEffectURL=function(id){
        var s=id==null?'':String(id).replace(/_mc$/i,'');
        if(Object.prototype.hasOwnProperty.call(mcEffectAlias,s)){
          return origMcEff.call(this,mcEffectAlias[s]);
        }
        return origMcEff.apply(this,arguments);
      };
      U.__mcEffectAliasGuard=true;
    }
    var origDbEff=U.getEffectURL;
    if(origDbEff && !U.__dbEffectAliasGuard){
      U.getEffectURL=function(id){
        var s=id==null?'':String(id).replace(/_db$/i,'');
        if(Object.prototype.hasOwnProperty.call(dbEffectAlias,s)){
          return origDbEff.call(this,dbEffectAlias[s]);
        }
        return origDbEff.apply(this,arguments);
      };
      U.__dbEffectAliasGuard=true;
    }
    var origXianMo=U.getXianMoImg;
    if(origXianMo && !U.__xianMoExtensionGuard){
      U.getXianMoImg=function(name,ext){
        if(!name) return origXianMo.apply(this,arguments);
        var raw=String(name).trim();
        var rm=this.resourceMap||{};
        var fields=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('recruit')||'') : '';
        if(raw && Object.keys(rm).length){
          var hit=lookupResmapWithExts(rm,'/recruit'+fields,raw,ext||'jpg');
          if(hit) return hit;
        }
        return origXianMo.apply(this,arguments);
      };
      U.__xianMoExtensionGuard=true;
    }
    function wrapDirResmapGuard(methodName, subDir, defaultExt){
      var origFn=U[methodName];
      var flag='__shj2026'+methodName.charAt(0).toUpperCase()+methodName.slice(1)+'Guard';
      if(!origFn || U[flag]) return;
      U[flag]=true;
      U[methodName]=function(name,ext){
        if(!name) return origFn.apply(this,arguments);
        var rm=this.resourceMap||{};
        var raw=String(name).trim();
        var fields=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir(subDir)||'') : '';
        if(raw && Object.keys(rm).length){
          var dExt=(typeof ext==='string' && ext) ? ext.replace(/^\./,'') : (defaultExt||'png');
          var hit=lookupResmapWithExts(rm,'/'+subDir+fields,raw,dExt);
          if(hit) return hit;
        }
        return origFn.apply(this,arguments);
      };
    }
    wrapDirResmapGuard('getDivineSoldiersImgUrl','divine_soldiers','png');
    wrapDirResmapGuard('getGodStoneURL','godStone','png');
    wrapDirResmapGuard('getVeinImgUrl','warrule','png');
    wrapDirResmapGuard('getMagicalImgUrl','magicalpower','png');
    wrapDirResmapGuard('getGreekImg','greece','png');
    wrapDirResmapGuard('getMistThingImgUrl','mist/object','png');
    wrapDirResmapGuard('getKingsThingImgUrl','kings/object','png');
    wrapDirResmapGuard('getFormationURL','fazhen','png');
    wrapDirResmapGuard('getGoddevilURL','goddevil','png');
    wrapDirResmapGuard('getShanHaiChengJiuPng','battlefield','png');
    wrapDirResmapGuard('getShanhaiPictureURL','battlefield','png');
    wrapDirResmapGuard('getShenMoDaoImgUrl','devilWay','png');
    wrapDirResmapGuard('getFightIconURL','fighticon','png');
    var origFashionCard=U.getFashionCardImgURL;
    if(origFashionCard && !U.__shj2026FashionCardGuard){
      U.__shj2026FashionCardGuard=true;
      U.getFashionCardImgURL=function(name,ext){
        if(!name) return origFashionCard.apply(this,arguments);
        var rm=this.resourceMap||{};
        if(Object.keys(rm).length){
          var fields=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('fashioncard')||'') : '';
          var raw=String(name).trim()+(ext?String(ext):'');
          var hit=lookupResmapWithExts(rm,'/fashioncard'+fields,raw,'png');
          if(hit) return hit;
          var fm=raw.match(/^(card_)?(1800[235]01)(.*)$/);
          if(fm){
            var cands=['1800101','1800401'];
            for(var fi=0;fi<cands.length;fi++){
              var altHit=lookupResmapWithExts(rm,'/fashioncard'+fields,(fm[1]||'')+cands[fi]+fm[3],'png');
              if(altHit) return altHit;
            }
            var fbCard=lookupResmapWithExts(rm,'/fashioncard'+fields,'card_180010101','png');
            if(fbCard) return fbCard;
          }
        }
        return origFashionCard.apply(this,arguments);
      };
    }
    var origFashionImg=U.getFashionImgURL;
    if(origFashionImg && !U.__shj2026FashionImgGuard){
      U.__shj2026FashionImgGuard=true;
      U.getFashionImgURL=function(id,ext){
        if(id==null) return origFashionImg.apply(this,arguments);
        var rm=this.resourceMap||{};
        if(Object.keys(rm).length){
          var fields=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('fashionicon')||'') : '';
          var sid=String(id).trim();
          var fname=ext ? (sid+String(ext)) : (sid.indexOf('_')<0 ? (sid+'_i') : sid);
          var hit=lookupResmapWithExts(rm,'/fashionicon'+fields,fname,'png');
          if(hit) return hit;
          var fm=fname.match(/^(?:20)?(1800[235]01)(.*)$/);
          if(fm){
            var itemVer=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('itemicon')||'') : '';
            var itemHit=/^201800[235]01/.test(sid) ? lookupResmapWithExts(rm,'/itemicon'+itemVer,sid,'png') : null;
            if(itemHit) return itemHit;
            var cands=['1800101','1800401'];
            for(var fi=0;fi<cands.length;fi++){
              var altHit=lookupResmapWithExts(rm,'/fashionicon'+fields,cands[fi]+fm[2],'png');
              if(altHit) return altHit;
            }
            var fbIcon=lookupResmapWithExts(rm,'/fashionicon'+fields,'1800101_120_10_1','png');
            if(fbIcon) return fbIcon;
          }
        }
        return origFashionImg.apply(this,arguments);
      };
    }
    var origXianLvName=U.getXianLvNameImgURL;
    if(origXianLvName && !U.__shj2026XianLvNameGuard){
      U.__shj2026XianLvNameGuard=true;
      U.getXianLvNameImgURL=function(id,prefix){
        if(!id) return origXianLvName.apply(this,arguments);
        var rm=this.resourceMap||{};
        if(Object.keys(rm).length){
          var fields=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('fullbodyicon')||'') : '';
          var stem=(prefix?String(prefix):'')+String(id).trim();
          var hit=lookupResmapWithExts(rm,'/fullbodyicon'+fields,stem,'png');
          if(hit) return hit;
          if(Object.prototype.hasOwnProperty.call(wave22NameAlias,stem)){
            var w22NameHit=lookupResmapWithExts(rm,'/fullbodyicon'+fields,wave22NameAlias[stem],'png');
            if(w22NameHit) return w22NameHit;
          }
          if(/^name_1800[235]01$/.test(stem)){
            var fbName=lookupResmapWithExts(rm,'/fullbodyicon'+fields,'name_1800101','png');
            if(fbName) return fbName;
          }
        }
        return origXianLvName.apply(this,arguments);
      };
    }
    var origPartnerFull=U.getPartnerFullImgURL;
    if(origPartnerFull && !U.__shj2026PartnerFullGuard){
      U.__shj2026PartnerFullGuard=true;
      U.getPartnerFullImgURL=function(id,suffix){
        if(!id) return origPartnerFull.apply(this,arguments);
        var rm=this.resourceMap||{};
        if(Object.keys(rm).length){
          var fields=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('fullbodyicon')||'') : '';
          var stem=String(id).trim()+(suffix?String(suffix):'');
          var hit=lookupResmapWithExts(rm,'/fullbodyicon'+fields,stem,'jpg');
          if(hit) return hit;
          if(Object.prototype.hasOwnProperty.call(wave22FullAlias,stem)){
            var altHit=lookupResmapWithExts(rm,'/fullbodyicon'+fields,wave22FullAlias[stem],'jpg');
            if(altHit) return altHit;
          }
        }
        return origPartnerFull.apply(this,arguments);
      };
    }
    var origActionUrl=U.getActionURL;
    if(origActionUrl && !U.__shj2026ActionUrlGuard){
      U.__shj2026ActionUrlGuard=true;
      U.getActionURL=function(id,animName){
        var s=id==null?'':String(id).split('_')[0];
        if(s==='29560300'){
          var mappedAnim=String(animName||'29560300').replace(/^29560300/,'29560200');
          return origActionUrl.call(this,'29560200',mappedAnim);
        }
        return origActionUrl.apply(this,arguments);
      };
    }
    var origMcAct=U.getMcActionURL;
    if(origMcAct && !U.__shj2026McActionGuard){
      U.__shj2026McActionGuard=true;
      U.getMcActionURL=function(resId,animName,dirName){
        var dir=dirName||'action2';
        var stem=String(resId||'').split('_')[0];
        var rm=this.resourceMap||{};
        if(dir==='action2' && Object.keys(rm).length){
          var ver=this.getUrlVerTagWithItemName ? (this.getUrlVerTagWithItemName('action2/'+stem)||'') : '';
          var checkPath='/action2/'+stem+ver+'/'+animName+'_tex.png';
          if(!Object.prototype.hasOwnProperty.call(rm,checkPath)){
            var mappedRes=Object.prototype.hasOwnProperty.call(wave22ModelAlias,stem) ? wave22ModelAlias[stem] : (/^1800[235]011$/.test(stem) ? '18001011' : null);
            if(mappedRes){
              var mappedAnim=String(animName||'').indexOf(stem)===0 ? (mappedRes+String(animName||'').slice(stem.length)) : String(animName||'');
              return origMcAct.call(this,mappedRes,mappedAnim,dir);
            }
          }
        }
        return origMcAct.apply(this,arguments);
      };
    }
    var origKingsMap=U.getKingsMapUrl;
    if(origKingsMap && !U.__shj2026KingsMapGuard){
      U.__shj2026KingsMapGuard=true;
      U.getKingsMapUrl=function(sub,file,ext){
        var rm=this.resourceMap||{};
        if(Object.keys(rm).length){
          var subStr=String(sub||'');
          var ver=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('kings/'+subStr)||'') : '';
          var dExt=(typeof ext==='string' && ext) ? ext : 'jpg';
          var hit=lookupResmapWithExts(rm,'/kings/'+subStr+ver,String(file||''),dExt);
          if(hit) return hit;
          var km=String(file||'').match(/^title_(\d+)$/i);
          if(subStr==='worldmap' && km){
            var n=parseInt(km[1],10)||11;
            var mappedTitle='title_'+((n>=11 && n<=20)?(90+n):101);
            var mistHit=lookupResmapWithExts(rm,'/mist/worldmap',mappedTitle,'png') || lookupResmapWithExts(rm,'/mist/worldmap','title_101','png');
            if(mistHit) return mistHit;
          }
        }
        return origKingsMap.apply(this,arguments);
      };
    }
    var origMistMap=U.getMistMapUrl;
    if(origMistMap && !U.__shj2026MistMapGuard){
      U.__shj2026MistMapGuard=true;
      U.getMistMapUrl=function(sub,file,ext){
        var rm=this.resourceMap||{};
        if(Object.keys(rm).length){
          var subStr=String(sub||'');
          var ver=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('mist/'+subStr)||'') : '';
          var dExt=(typeof ext==='string' && ext) ? ext : 'jpg';
          var hit=lookupResmapWithExts(rm,'/mist/'+subStr+ver,String(file||''),dExt);
          if(hit) return hit;
          if(subStr==='worldmap' && /^title_/i.test(String(file||''))){
            var fbMist=lookupResmapWithExts(rm,'/mist/worldmap','title_101','png');
            if(fbMist) return fbMist;
          }
        }
        return origMistMap.apply(this,arguments);
      };
    }
    var origSkillImg=U.getSkillImgURL;
    if(origSkillImg && !U.__shj2026SkillImgGuard){
      U.__shj2026SkillImgGuard=true;
      U.getSkillImgURL=function(id,suffix){
        var rm=this.resourceMap||{};
        if(id!=null && Object.keys(rm).length){
          var fields=this.getUrlVerTagWithDir ? (this.getUrlVerTagWithDir('skillicon')||'') : '';
          var sid=String(id).trim();
          var stem=suffix ? (sid+'_'+suffix) : sid;
          var hit=lookupResmapWithExts(rm,'/skillicon'+fields,stem,'png');
          if(hit) return hit;
          if(/^306[235]011\d0$/.test(sid)){
            var altStem=suffix ? ('306101110_'+suffix) : '306101110';
            var altHit=lookupResmapWithExts(rm,'/skillicon'+fields,altStem,'png');
            if(altHit) return altHit;
          }
        }
        return origSkillImg.apply(this,arguments);
      };
    }
    return true;
  }
  function wrapIdFilter(proto, methodName, flagName, getExpectedId, allowNullExpected){
    if(!proto || !Object.prototype.hasOwnProperty.call(proto,methodName) || typeof proto[methodName]!=='function' || Object.prototype.hasOwnProperty.call(proto,flagName)) return;
    proto[flagName]=true;
    var orig=proto[methodName];
    proto[methodName]=function(pkt){
      if(!pkt) return;
      var expected=getExpectedId.call(this,pkt);
      if(expected==null || expected===''){
        if(!allowNullExpected) return;
      } else if(Number(pkt.id)!==Number(expected)){
        return;
      }
      return orig.apply(this,arguments);
    };
  }
  function wrapRequireData(proto, methodName, flagName, needActId){
    if(!proto || !Object.prototype.hasOwnProperty.call(proto,methodName) || typeof proto[methodName]!=='function' || Object.prototype.hasOwnProperty.call(proto,flagName)) return;
    proto[flagName]=true;
    var orig=proto[methodName];
    proto[methodName]=function(){
      if(!this.data || !this.data.data || !this.data.config) return;
      if(needActId && this.data.act_id==null && this.data.data.id!=null) this.data.act_id=this.data.data.id;
      return orig.apply(this,arguments);
    };
  }
  function installActivityWindowGuards(){
    if(window.FuLiWindow && FuLiWindow.prototype){
      var F=FuLiWindow.prototype;
      if(typeof F.update==='function' && !F.__shj2026TabFilter){
        F.__shj2026TabFilter=true;
        var origFUpdate=F.update;
        F.update=function(pkt){
          if(!pkt || (this.tabBarIndex && Number(pkt.id)!==Number(this.tabBarIndex))) return;
          var res=origFUpdate.apply(this,arguments);
          if(this.contentView && this.contentView.data && this.contentView.data.act_id==null){
            this.contentView.data.act_id=pkt.id;
          }
          return res;
        };
      }
    }
    if(window.WelfareView && WelfareView.prototype){
      var W=WelfareView.prototype;
      if(typeof W.initData==='function' && !W.__shj2026ActIdNorm){
        W.__shj2026ActIdNorm=true;
        var origWInit=W.initData;
        W.initData=function(d){
          if(d && typeof d==='object'){
            if(d.act_id==null && d.data && d.data.id!=null) d.act_id=d.data.id;
            if(d.main_id==null) d.main_id=990000;
          }
          return origWInit.apply(this,arguments);
        };
      }
      wrapRequireData(W,'updateInfo','__shj2026DataGuard',true);
      wrapIdFilter(W,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.SigninView && SigninView.prototype){
      wrapRequireData(SigninView.prototype,'updateInfo','__shj2026DataGuard',false);
      wrapIdFilter(SigninView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.data&&this.data.data.id;});
    }
    if(window.GrowthFundView && GrowthFundView.prototype){
      wrapRequireData(GrowthFundView.prototype,'updateInfo','__shj2026DataGuard',false);
      wrapIdFilter(GrowthFundView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.data&&this.data.data.id;});
    }
    if(window.MonthCardView && MonthCardView.prototype){
      wrapRequireData(MonthCardView.prototype,'updateInfo','__shj2026DataGuard',false);
      wrapIdFilter(MonthCardView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.data&&this.data.data.id;});
    }
    if(window.ChaoZhiFundView && ChaoZhiFundView.prototype){
      wrapRequireData(ChaoZhiFundView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ChaoZhiFundView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.data&&this.data.data.id;});
    }
    if(window.ActivityKFBuyWindow1 && ActivityKFBuyWindow1.prototype){
      var KFB=ActivityKFBuyWindow1.prototype;
      wrapIdFilter(KFB,'update','__shj2026TabFilter',function(){return this.tabBarIndex;},true);
      if(typeof KFB.updateGiftBag==='function' && !KFB.__shj2026GiftBagFilter){
        KFB.__shj2026GiftBagFilter=true;
        var origKfbGiftBag=KFB.updateGiftBag;
        KFB.updateGiftBag=function(pkt){
          if(!pkt || Number(this.tabBarIndex)!==9999999) return;
          return origKfbGiftBag.apply(this,arguments);
        };
      }
    }
    if(window.DayWelfareSecView && DayWelfareSecView.prototype){
      var DWS=DayWelfareSecView.prototype;
      if(typeof DWS.updateInfo==='function' && !DWS.__shj2026DataGuard){
        DWS.__shj2026DataGuard=true;
        var origDwsUpdateInfo=DWS.updateInfo;
        DWS.updateInfo=function(){
          if(!this.data || !Array.isArray(this.data.infos) || this.data.infos.length<=0) return;
          return origDwsUpdateInfo.apply(this,arguments);
        };
      }
      if(typeof DWS.choseInfo==='function' && !DWS.__shj2026ChoseGuard){
        DWS.__shj2026ChoseGuard=true;
        var origDwsChose=DWS.choseInfo;
        DWS.choseInfo=function(idx){
          this.choseIndex=idx;
          var item=this.sumData&&this.sumData[idx];
          if(!item || !item.item_show) return;
          if(!Array.isArray(item.list)) item.list=[];
          var cid=this['one_key_buy_id'+idx];
          if(cid!=null && window.Config && Config.getChargesConfigById && !Config.getChargesConfigById(cid)) return;
          return origDwsChose.apply(this,arguments);
        };
      }
      if(typeof DWS.clickYJGM==='function' && !DWS.__shj2026YjgmGuard){
        DWS.__shj2026YjgmGuard=true;
        var origDwsClick=DWS.clickYJGM;
        DWS.clickYJGM=function(){
          if(!this.sumData || !this.sumData[this.choseIndex]) return;
          return origDwsClick.apply(this,arguments);
        };
      }
    }
    if(window.DayWelfareView && DayWelfareView.prototype){
      var DWV=DayWelfareView.prototype;
      if(typeof DWV.updateInfo==='function' && !DWV.__shj2026DataGuard){
        DWV.__shj2026DataGuard=true;
        var origDwvUpdate=DWV.updateInfo;
        DWV.updateInfo=function(){
          if(!this.data || !Array.isArray(this.data.infos) || this.data.infos.length<=0) return;
          return origDwvUpdate.apply(this,arguments);
        };
      }
    }
    if(window.KaiFuTeHuiView && KaiFuTeHuiView.prototype){
      wrapRequireData(KaiFuTeHuiView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(KaiFuTeHuiView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.data&&this.data.data.id;});
      if(typeof KaiFuTeHuiView.prototype.update==='function' && !Object.prototype.hasOwnProperty.call(KaiFuTeHuiView.prototype,'__shj2026KfthServerDefaultGuard')){
        KaiFuTeHuiView.prototype.__shj2026KfthServerDefaultGuard=true;
        var origKfthUpd=KaiFuTeHuiView.prototype.update;
        KaiFuTeHuiView.prototype.update=function(){
          if(this.data && this.data.config) ensureServerDefaultGift(this.data.config);
          return origKfthUpd.apply(this,arguments);
        };
      }
    }
    if(window.SupermanWindow && SupermanWindow.prototype){
      wrapIdFilter(SupermanWindow.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.id;});
    }
    if(window.OneYuanGiftWindow && OneYuanGiftWindow.prototype){
      wrapIdFilter(OneYuanGiftWindow.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.id;});
    }
    if(window.SixActWindow && SixActWindow.prototype){
      wrapIdFilter(SixActWindow.prototype,'updataView','__shj2026AwardFilter',function(){return this.data&&this.data.id;});
    }
    if(window.BadNotesWindow && BadNotesWindow.prototype){
      wrapIdFilter(BadNotesWindow.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.id;});
    }
    if(window.TreasureWindow && TreasureWindow.prototype){
      wrapIdFilter(TreasureWindow.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.id;});
    }
    if(window.FszcZLWindow && FszcZLWindow.prototype){
      wrapIdFilter(FszcZLWindow.prototype,'updateView','__shj2026TabFilter',function(){return this.data&&this.data.tabIdx;});
    }
    if(window.SevenGoalWindow && SevenGoalWindow.prototype){
      wrapIdFilter(SevenGoalWindow.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.id;});
    }
    function resolveActCfg(aid){
      if(!window.Config) return null;
      var c=Config.getActConfigById && Config.getActConfigById(aid);
      if(!c && Config.getActTypeXXConfigkey) c=Config.getActTypeXXConfigkey(aid,'act'+aid+'_config');
      return c;
    }
    function pickMissingSubView(actId, actType, forBottom3){
      if(actId===3001001 || actType===3001000){
        if(forBottom3 && window.ActListRankView) return new ActListRankView();
        if(window.ActivityListOrRankView) return new ActivityListOrRankView();
      }
      if(window.ACTID_TYPE && actType===ACTID_TYPE.GIFT_BUY && window.ActivityOpenView) return new ActivityOpenView();
      if(window.ACTID_TYPE && actType===ACTID_TYPE.WEEK_WELFARE && window.WeekWelfareView) return new WeekWelfareView();
      if(forBottom3){
        var T=window.ACTID_TYPE||{};
        if(actId===9010101 || actType===T.THEME_RECRUIT){ if(window.ThemeRecruitView) return new ThemeRecruitView(); }
        if(actId===9010301 || actType===T.THEME_GIFT){ if(window.ActivityGiftView) return new ActivityGiftView(); }
        if(actId===9011301 || actType===T.ZHANLIDABIAO_TASK){ if(window.ActivityZhanLiTaskView) return new ActivityZhanLiTaskView(); }
        if((actId===4017101 || actType===T.FORMATION_XUNBAO_ACT) && window.ActFormationGetView) return new ActFormationGetView();
        if((actId===4017301 || actType===T.FAZHEN_ZHANLING_ACT) && window.ActivityStarGiftView) return new ActivityStarGiftView();
        if((actId===4017201 || actType===T.FORMATION_XUNBAO_TASK) && window.ActivityOpenView) return new ActivityOpenView();
        if(actId===9010201||actId===9010401||actId===9010501||actId===9010601||actId===9010701||
           actId===9011001||actId===9011201||actId===9012001||
           actType===T.DOUSHI_TASK||actType===T.LIMITSHOP_TASK||actType===T.THEME_UP_STAR||
           actType===T.THEME_RECHARGE||actType===T.THEME_SIGNIN||actType===T.ZHOUMWTYPE_TASK||
           actType===T.ZHOUMWTYPE_TASK2||actType===T.THEME_RECHARGE2){
          if(window.ActivityOpenView) return new ActivityOpenView();
        }
      }
      return null;
    }
    if(window.ActivityBottom3Window && ActivityBottom3Window.prototype){
      var AB3=ActivityBottom3Window.prototype;
      if(typeof AB3.update==='function' && !AB3.__shj2026MissingBranchGuard){
        AB3.__shj2026MissingBranchGuard=true;
        var origAb3Update=AB3.update;
        AB3.update=function(pkt){
          var res=origAb3Update.apply(this,arguments);
          if(!this.contentView && pkt && pkt.left_time>-1 && (!this.tabBarIndex || Number(pkt.id)===Number(this.tabBarIndex)) && this.grpView){
            var aid=Number(pkt.id);
            var atype=window.GameCache && GameCache.ActivityCache ? GameCache.ActivityCache.getActType(aid) : 0;
            var view=pickMissingSubView(aid,atype,true);
            if(view){
              this.contentView=view;
              if(typeof this.bgAdapter==='function') this.bgAdapter('bottom');
              var cfg=resolveActCfg(aid);
              if(cfg && cfg.picture && this.imgBg && window.URLManager) this.imgBg.source=URLManager.getPictureImgURL(cfg.picture,'jpg');
              this.grpView.addChild(view);
              if(typeof view.initData==='function') view.initData({data:pkt,config:cfg,main_id:this.mainId,act_id:aid});
            }
          }
          return res;
        };
      }
    }
    if(window.ActivityWindow && ActivityWindow.prototype){
      var AW=ActivityWindow.prototype;
      if(typeof AW.update==='function' && !AW.__shj2026MissingBranchGuard){
        AW.__shj2026MissingBranchGuard=true;
        var origAwUpdate=AW.update;
        AW.update=function(pkt){
          var res=origAwUpdate.apply(this,arguments);
          if(!this.contentView && pkt && pkt.left_time>-1 && (!this.tabBarIndex || Number(pkt.id)===Number(this.tabBarIndex)) && this.groupContent){
            var aid=Number(pkt.id);
            var atype=window.GameCache && GameCache.ActivityCache ? GameCache.ActivityCache.getActType(aid) : 0;
            if(aid===3001001 || atype===3001000){
              var view=pickMissingSubView(aid,atype,false);
              if(view){
                this.contentView=view;
                var cfg=resolveActCfg(aid);
                if(cfg && cfg.picture && this.imgBg && window.URLManager) this.imgBg.source=URLManager.getPictureImgURL(cfg.picture,'jpg');
                this.groupContent.addChild(view);
                if(typeof view.initData==='function') view.initData({data:pkt,config:cfg,main_id:this.mainId,act_id:aid});
              }
            }
          }
          return res;
        };
      }
    }
    if(window.ActivityListOrRankView && ActivityListOrRankView.prototype){
      var LR=ActivityListOrRankView.prototype;
      wrapRequireData(LR,'update','__shj2026DataGuard',false);
      wrapIdFilter(LR,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
      if(typeof LR.reqRank==='function' && !LR.__shj2026SpeedRankGuard){
        LR.__shj2026SpeedRankGuard=true;
        var origLrReq=LR.reqRank;
        LR.reqRank=function(){
          var aid=this.data&&this.data.act_id;
          var atype=window.GameCache && GameCache.ActivityCache && aid ? GameCache.ActivityCache.getActType(aid) : 0;
          if(aid===3001001 || atype===3001000){
            if(this.btn0 && typeof this.btn0.setBtnLabel==='function') this.btn0.setBtnLabel('速战达人',26,16777215);
            if(this.btn1 && typeof this.btn1.setBtnLabel==='function') this.btn1.setBtnLabel('排行奖励',26,16777215);
            if(this.lab0) this.lab0.text='速战达人';
            if(this.lab1) this.lab1.text='排行奖励';
            if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.common){
              ProxyManager.instance.common.reqRankList((window.RANK_TYPE && RANK_TYPE.LUANDOU_ELITE) || 9);
            }
            return;
          }
          return origLrReq.apply(this,arguments);
        };
      }
      if(typeof LR.update==='function' && !LR.__shj2026SpeedRankTitleGuard){
        LR.__shj2026SpeedRankTitleGuard=true;
        var origLrUpdate=LR.update;
        LR.update=function(){
          var res=origLrUpdate.apply(this,arguments);
          var aid=this.data&&this.data.act_id;
          var atype=window.GameCache && GameCache.ActivityCache && aid ? GameCache.ActivityCache.getActType(aid) : 0;
          if((aid===3001001 || atype===3001000) && this.selIdex!==0 && this.my_power && !this.my_power.text){
            this.my_power.text=(this.data.config&&this.data.config.rank_title)||'通关次数';
          }
          return res;
        };
      }
      if(typeof LR.clickShow==='function' && !LR.__shj2026SpeedClickGuard){
        LR.__shj2026SpeedClickGuard=true;
        var origLrClick=LR.clickShow;
        LR.clickShow=function(kind){
          var aid=this.data&&this.data.act_id;
          var atype=window.GameCache && GameCache.ActivityCache && aid ? GameCache.ActivityCache.getActType(aid) : 0;
          if(kind===1 && (aid===3001001 || atype===3001000) && this.config && window.GlobalView){
            GlobalView.addActivityAwardPreView({type:(window.RANK_TYPE && RANK_TYPE.LUANDOU_ELITE) || 9,awards:this.config.rank_award});
            return;
          }
          return origLrClick.apply(this,arguments);
        };
      }
    }
    if(window.ActListRankView && ActListRankView.prototype && typeof ActListRankView.prototype.reqRank==='function' && !Object.prototype.hasOwnProperty.call(ActListRankView.prototype,'__shj2026SpeedRankGuard')){
      ActListRankView.prototype.__shj2026SpeedRankGuard=true;
      var origAlrReq=ActListRankView.prototype.reqRank;
      ActListRankView.prototype.reqRank=function(){
        var aid=this.data&&this.data.act_id;
        var atype=window.GameCache && GameCache.ActivityCache && aid ? GameCache.ActivityCache.getActType(aid) : 0;
        if(aid===3001001 || atype===3001000){
          if(this.lab0) this.lab0.text='速战达人';
          if(this.lab1) this.lab1.text='排行奖励';
          if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.common){
            ProxyManager.instance.common.reqRankList((window.RANK_TYPE && RANK_TYPE.LUANDOU_ELITE) || 9);
          }
          return;
        }
        return origAlrReq.apply(this,arguments);
      };
    }
    if(window.ActivityZhanLiTaskView && ActivityZhanLiTaskView.prototype){
      wrapRequireData(ActivityZhanLiTaskView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ActivityZhanLiTaskView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.XianShiExchargeView && XianShiExchargeView.prototype){
      wrapRequireData(XianShiExchargeView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(XianShiExchargeView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.WeekWelfareView && WeekWelfareView.prototype){
      wrapRequireData(WeekWelfareView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(WeekWelfareView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.ActivityGiftView && ActivityGiftView.prototype){
      wrapRequireData(ActivityGiftView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ActivityGiftView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.ActUpgradeGiftView && ActUpgradeGiftView.prototype){
      wrapRequireData(ActUpgradeGiftView.prototype,'update','__shj2026DataGuard',false);
    }
    if(window.ThemeRecruitView && ThemeRecruitView.prototype){
      var TRV=ThemeRecruitView.prototype;
      if(typeof TRV.initShow==='function' && !TRV.__shj2026InitCfgGuard){
        TRV.__shj2026InitCfgGuard=true;
        var origTrvInit=TRV.initShow;
        TRV.initShow=function(){
          if(!this.config) this.config={};
          return origTrvInit.apply(this,arguments);
        };
      }
      wrapRequireData(TRV,'update','__shj2026DataGuard',false);
      if(typeof TRV.update==='function' && !TRV.__shj2026HeroBtnGuard){
        TRV.__shj2026HeroBtnGuard=true;
        var origTrvUpdate=TRV.update;
        TRV.update=function(){
          var res=origTrvUpdate.apply(this,arguments);
          if(this.btnHeroShow && this.config) this.btnHeroShow.visible=Boolean(this.config.fight_data_id);
          return res;
        };
      }
      wrapIdFilter(TRV,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.ActivityOpenView && ActivityOpenView.prototype){
      wrapRequireData(ActivityOpenView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ActivityOpenView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.TenAwardWindow && TenAwardWindow.prototype){
      var TA=TenAwardWindow.prototype;
      if(typeof TA.updataView==='function' && !TA.__shj2026InfoGuard){
        TA.__shj2026InfoGuard=true;
        var origTaView=TA.updataView;
        TA.updataView=function(pkt){
          if(!pkt || !this.data || Number(pkt.id)!==Number(this.data.id) || !Array.isArray(pkt.infos) || pkt.infos.length<3) return;
          return origTaView.apply(this,arguments);
        };
      }
      if(typeof TA.updateBtnState==='function' && !TA.__shj2026BtnGuard){
        TA.__shj2026BtnGuard=true;
        var origTaBtn=TA.updateBtnState;
        TA.updateBtnState=function(pkt){
          if(!pkt || !this.data || Number(pkt.id)!==Number(this.data.id) || !Array.isArray(pkt.infos) || pkt.infos.length<2) return;
          return origTaBtn.apply(this,arguments);
        };
      }
    }
    if(window.ActUpStarGiftPushWindow && ActUpStarGiftPushWindow.prototype){
      var US=ActUpStarGiftPushWindow.prototype;
      if(typeof US.initView==='function' && !US.__shj2026InitGuard){
        US.__shj2026InitGuard=true;
        var origUsInit=US.initView;
        US.initView=function(){
          if(!this.data || !this.data.id) return;
          var aid=this.data.tab&&this.data.tab[2]!=null?+this.data.tab[2]:this.data.id;
          if(window.Config && Config.getActConfigById && !Config.getActConfigById(aid)) return;
          return origUsInit.apply(this,arguments);
        };
      }
      if(typeof US.setView==='function' && !US.__shj2026ViewGuard){
        US.__shj2026ViewGuard=true;
        var origUsSet=US.setView;
        US.setView=function(pkt){
          if(!pkt || !this.data || Number(pkt.id)!==Number(this.data.id)) return;
          if(window.Config && Config.getActConfigById && !Config.getActConfigById(this.data.id)) return;
          return origUsSet.apply(this,arguments);
        };
      }
      if(typeof US.updateTime==='function' && !US.__shj2026TimeGuard){
        US.__shj2026TimeGuard=true;
        var origUsTime=US.updateTime;
        US.updateTime=function(){
          if(!this.data || !this.data.id) return;
          return origUsTime.apply(this,arguments);
        };
      }
    }
    if(window.ActivityJieRiBossWindow && ActivityJieRiBossWindow.prototype){
      var JB=ActivityJieRiBossWindow.prototype;
      if(typeof JB.update==='function' && !JB.__shj2026IdGuard){
        JB.__shj2026IdGuard=true;
        var origJbUpdate=JB.update;
        JB.update=function(pkt){
          if(!pkt || !this.data || Number(pkt.id)!==Number(this.data.id)) return;
          if(window.Config && Config.getActConfigById && !Config.getActConfigById(pkt.id)) return;
          return origJbUpdate.apply(this,arguments);
        };
      }
    }
    var calWinNames=['ActivityCalendarWindow','ActivityCalendarQDWindow','ActivityCalendarSDWindow'];
    for(var ci=0;ci<calWinNames.length;ci++){
      var CW=window[calWinNames[ci]];
      if(CW && CW.prototype && typeof CW.prototype.update==='function' && !CW.prototype.__shj2026CalGuard){
        (function(proto){
          proto.__shj2026CalGuard=true;
          var origCalUpdate=proto.update;
          proto.update=function(pkt){
            if(!this.data || !this.data.id) return;
            if(pkt && pkt.id!=null && Number(pkt.id)!==Number(this.data.id)) return;
            return origCalUpdate.apply(this,arguments);
          };
        })(CW.prototype);
      }
    }
    if(window.QuanMinfuliView && QuanMinfuliView.prototype){
      var QM=QuanMinfuliView.prototype;
      if(typeof QM.getData==='function' && !QM.__shj2026DataGuard){
        QM.__shj2026DataGuard=true;
        var origQmGet=QM.getData;
        QM.getData=function(infos){
          if(!Array.isArray(infos) || infos.length<2 || !this.data || !this.data.data) return [];
          var cfg=window.Config && Config.getActConfigById ? Config.getActConfigById(this.type) : null;
          if(!cfg || !cfg.group_buy || !cfg.group_buy.group_award) return [];
          return origQmGet.apply(this,arguments);
        };
      }
      if(typeof QM.setView==='function' && !QM.__shj2026SetGuard){
        QM.__shj2026SetGuard=true;
        var origQmSet=QM.setView;
        QM.setView=function(rows){
          if(!rows) return;
          return origQmSet.apply(this,arguments);
        };
      }
    }
    if(window.LuckyTurningWindow && LuckyTurningWindow.prototype){
      var LT=LuckyTurningWindow.prototype;
      if(typeof LT.update==='function' && !LT.__shj2026LtGuard){
        LT.__shj2026LtGuard=true;
        var origLtUpdate=LT.update;
        LT.update=function(pkt){
          if(!pkt || !this.config) return;
          if(pkt.award!=null && Number(pkt.award)!==-1){
            var idx=Number(pkt.award);
            if(!Array.isArray(this.config.award) || idx<0 || idx>=this.config.award.length){
              pkt={last_time:pkt.last_time,count:pkt.count,award:-1,is_task:pkt.is_task};
            }
          }
          return origLtUpdate.call(this,pkt);
        };
      }
    }
    if(window.AnnounceGiftWindow && AnnounceGiftWindow.prototype){
      var AG=AnnounceGiftWindow.prototype;
      if(typeof AG.initView==='function' && !AG.__shj2026AgGuard){
        AG.__shj2026AgGuard=true;
        var origAgInit=AG.initView;
        AG.initView=function(){
          var oa=(window.Config && Config.getActConfigById) ? Config.getActConfigById('online_advance') : null;
          var cfg=this.data && oa ? oa[this.data.main_id] : null;
          if(!this.data || !cfg || !cfg.award || !cfg.award[this.data.day]){
            var self=this;
            if(this.btnGet && typeof this.btnGet.addClickListener==='function'){
              this.btnGet.addClickListener(function(){
                if(typeof self.closeView==='function') self.closeView();
                else if(typeof self['return']==='function') self['return']();
              },this);
            }
            setTimeout(function(){
              try{
                if(typeof self.closeView==='function') self.closeView();
                else if(typeof self['return']==='function') self['return']();
              }catch(_){}
            },0);
            return;
          }
          return origAgInit.apply(this,arguments);
        };
      }
    }
    if(window.DailyRechargeWindow && DailyRechargeWindow.prototype){
      var DR=DailyRechargeWindow.prototype;
      if(typeof DR.update==='function' && !DR.__shj2026TierClampGuard){
        DR.__shj2026TierClampGuard=true;
        var origDrUpdate=DR.update;
        DR.update=function(pkt){
          if(!pkt || !this.data || Number(pkt.id)!==Number(this.data.id)) return;
          var cfg=this.config || (window.Config && Config.getActConfigById && Config.getActConfigById(pkt.id));
          var maxTiers=(cfg && Array.isArray(cfg.label_dec) && cfg.label_dec.length>0) ? cfg.label_dec.length : 0;
          if(this.eTabBar && typeof this.eTabBar.numChildren==='number' && this.eTabBar.numChildren>0){
            maxTiers=maxTiers>0 ? Math.min(maxTiers,this.eTabBar.numChildren) : this.eTabBar.numChildren;
          }
          if(maxTiers>0 && Array.isArray(pkt.infos)){
            var changed=false;
            var nextInfos=pkt.infos.map(function(item){
              if(item && item.key==='again' && typeof item.value==='string'){
                var parts=item.value.split('_');
                if(parts.length>maxTiers){
                  changed=true;
                  return {key:item.key,value:parts.slice(0,maxTiers).join('_')};
                }
              }
              return item;
            });
            if(changed){
              pkt={id:pkt.id,left_time:pkt.left_time,infos:nextInfos,parms:pkt.parms,award:pkt.award};
            }
          }
          return origDrUpdate.call(this,pkt);
        };
      }
    }
    var calWinAll=['ActivityCalendarWindow','ActivityCalendarQDWindow','ActivityCalendarSDWindow'];
    for(var cwi=0;cwi<calWinAll.length;cwi++){
      var CalC=window[calWinAll[cwi]];
      if(CalC && CalC.prototype && typeof CalC.prototype.removeEvents==='function' && !CalC.prototype.__shj2026CalRemoveGuard){
        CalC.prototype.__shj2026CalRemoveGuard=true;
        CalC.prototype.removeEvents=function(){
          if(typeof this.removeEvent==='function' && window.EventConst){
            this.removeEvent(EventConst.RES_SINGLE_ACTIVITY_INFO,this.update);
            this.removeEvent(EventConst.UPDATE_BUY_BLACK,this.initView);
          }
        };
      }
    }
    if(window.ActCalendarWindow && ActCalendarWindow.prototype){
      var ACW=ActCalendarWindow.prototype;
      if(typeof ACW.onUpdateData==='function' && !ACW.__shj2026CalDataGuard){
        ACW.__shj2026CalDataGuard=true;
        var origAcwUpdate=ACW.onUpdateData;
        ACW.onUpdateData=function(pkt){
          if(!pkt || typeof pkt.infos!=='string'){
            pkt=pkt?{infos:pkt.infos==null?'':String(pkt.infos)}:{infos:''};
          }
          return origAcwUpdate.call(this,pkt);
        };
      }
    }
    if(window.ZhuchuangPKView && ZhuchuangPKView.prototype){
      var ZPK=ZhuchuangPKView.prototype;
      if(typeof ZPK.updateVoteBtnState==='function' && !ZPK.__shj2026ColGuard){
        ZPK.__shj2026ColGuard=true;
        var origZpkVote=ZPK.updateVoteBtnState;
        ZPK.updateVoteBtnState=function(){
          if(Array.isArray(this.xiazhuInfo)){
            for(var zi=0;zi<this.xiazhuInfo.length;zi++){
              var row=this.xiazhuInfo[zi];
              if(Array.isArray(row) && row.length<5){
                while(row.length<5) row.push('0');
              }
            }
          }
          return origZpkVote.apply(this,arguments);
        };
      }
    }
    var zhuItemNames=['ZhuchuangCommentItem','ZhuchuangSloganItem'];
    for(var zii=0;zii<zhuItemNames.length;zii++){
      var ZI=window[zhuItemNames[zii]];
      if(ZI && ZI.prototype){
        if(typeof ZI.prototype.onDataChanged==='function' && !ZI.prototype.__shj2026KeyGuard){
          (function(proto){
            proto.__shj2026KeyGuard=true;
            var origOnData=proto.onDataChanged;
            proto.onDataChanged=function(){
              if(this.data && typeof this.data.key==='string'){
                var parts=this.data.key.split('_');
                if(parts.length<4){
                  this.data={key:[parts[0]||'0',parts[1]||'0',parts[2]||'',parts[3]||'0'].join('_'),value:this.data.value};
                }
              }
              return origOnData.apply(this,arguments);
            };
            if(typeof proto.onClickHandler==='function'){
              var origOnClk=proto.onClickHandler;
              proto.onClickHandler=function(){
                if(!this.data || typeof this.data.key!=='string' || this.data.key.split('_').length<4) return;
                return origOnClk.apply(this,arguments);
              };
            }
          })(ZI.prototype);
        }
      }
    }
    if(window.ActivityXianMoWindow && ActivityXianMoWindow.prototype){
      wrapIdFilter(ActivityXianMoWindow.prototype,'update','__shj2026TabFilter',function(){return this.tabBarIndex;},true);
    }
    function isLawBuyOverrideAct(actId, cfg){
      if(Number(actId)!==8030501) return false;
      var c=cfg||(window.Config&&Config.getActConfigById&&Config.getActConfigById(actId));
      if(!c || !c.label || typeof c.label!=='object') return false;
      return Boolean(c.label.fly_1 && c.label['1']==null);
    }
    function withLawBuyActType(actId, cfg, fn, ctx, args){
      var ac=window.GameCache&&GameCache.ActivityCache;
      var T=window.ACTID_TYPE;
      if(!ac || typeof ac.getActType!=='function' || !T || T.LAW_BUY_ACT==null || !isLawBuyOverrideAct(actId, cfg)){
        return fn.apply(ctx,args||[]);
      }
      var origGetType=ac.getActType;
      ac.getActType=function(id){
        if(Number(id)===8030501) return T.LAW_BUY_ACT;
        return origGetType.apply(this,arguments);
      };
      try { return fn.apply(ctx,args||[]); }
      finally { ac.getActType=origGetType; }
    }
    if(window.ActivityBottomWindow && ActivityBottomWindow.prototype){
      var ABW=ActivityBottomWindow.prototype;
      wrapIdFilter(ABW,'update','__shj2026TabFilter',function(){
        return (this.arrList && this.currTabIdx!=null) ? this.arrList[this.currTabIdx] : null;
      },true);
      if(typeof ABW.update==='function' && !Object.prototype.hasOwnProperty.call(ABW,'__shj2026LawBuyRouteGuard')){
        ABW.__shj2026LawBuyRouteGuard=true;
        var origAbwUpdate=ABW.update;
        ABW.update=function(pkt){
          var aid=pkt&&pkt.id;
          return withLawBuyActType(aid,null,origAbwUpdate,this,arguments);
        };
      }
    }
    var w6Views=[
      ['LawBuyView','update','updateGetAward'],
      ['LawDayDiscountView','updateInfo','updateGetAward'],
      ['LawAchievementView','update','updateGetAward'],
      ['ActFatalityAltarView','update','updateGetAward'],
      ['ActNewYearStartView','update',null],
      ['ActScrapeView','update','updateGetAward'],
      ['ActRankView','update',null],
      ['ActSpringPVEView','updateInfo','updateGetAward'],
      ['ActNewYearCiFuView','update','updateGetAward'],
      ['ActPuzzleView','update','updateGetAward'],
      ['ActQueqiaoView','update','updateGetAward'],
      ['ActivityHeFuTigerNewView','update','updateGetAward']
    ];
    for(var w6i=0;w6i<w6Views.length;w6i++){
      var spec=w6Views[w6i], VCls=window[spec[0]];
      if(VCls && VCls.prototype){
        if(spec[1]) wrapRequireData(VCls.prototype,spec[1],'__shj2026DataGuard',false);
        if(spec[2]) wrapIdFilter(VCls.prototype,spec[2],'__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
      }
    }
    if(window.LawBuyView && LawBuyView.prototype && typeof LawBuyView.prototype.update==='function' && !Object.prototype.hasOwnProperty.call(LawBuyView.prototype,'__shj2026LawBuyTypeGuard')){
      LawBuyView.prototype.__shj2026LawBuyTypeGuard=true;
      var origLbUpdate=LawBuyView.prototype.update;
      LawBuyView.prototype.update=function(){
        var aid=this.data&&this.data.act_id;
        return withLawBuyActType(aid,this.data&&this.data.config,origLbUpdate,this,arguments);
      };
    }
    if(window.XianMoListActItemView && XianMoListActItemView.prototype){
      var XMI=XianMoListActItemView.prototype;
      if(typeof XMI.onDataChanged==='function' && !Object.prototype.hasOwnProperty.call(XMI,'__shj2026LawBuyItemGuard')){
        XMI.__shj2026LawBuyItemGuard=true;
        var origXmiData=XMI.onDataChanged;
        XMI.onDataChanged=function(){
          var d=this.data;
          if(d && d.config && d.config.recharge_id!=null && !d.config.award && d.parms && Number(d.parms.id)===8030501){
            return withLawBuyActType(8030501,null,origXmiData,this,arguments);
          }
          return origXmiData.apply(this,arguments);
        };
      }
      if(typeof XMI.onClick==='function' && !Object.prototype.hasOwnProperty.call(XMI,'__shj2026LawBuyClickGuard')){
        XMI.__shj2026LawBuyClickGuard=true;
        var origXmiClick=XMI.onClick;
        XMI.onClick=function(){
          var d=this.data;
          if(d && d.config && d.config.recharge_id!=null && !d.config.award && d.parms && Number(d.parms.id)===8030501){
            return withLawBuyActType(8030501,null,origXmiClick,this,arguments);
          }
          return origXmiClick.apply(this,arguments);
        };
      }
    }
    if(window.AlertTeHuiGiftView && AlertTeHuiGiftView.prototype && typeof AlertTeHuiGiftView.prototype.updateView==='function' && !Object.prototype.hasOwnProperty.call(AlertTeHuiGiftView.prototype,'__shj2026DataGuard')){
      AlertTeHuiGiftView.prototype.__shj2026DataGuard=true;
      var origThgUpdate=AlertTeHuiGiftView.prototype.updateView;
      AlertTeHuiGiftView.prototype.updateView=function(pkt){
        var cfg=(pkt && pkt.act_id!=null && window.Config && Config.getActConfigById) ? Config.getActConfigById(pkt.act_id) : null;
        if(!pkt || !cfg || !cfg.item_label || !cfg.item_label[pkt.item] || !cfg.label) return;
        return origThgUpdate.apply(this,arguments);
      };
    }
    if(window.ActivityStarGiftView && ActivityStarGiftView.prototype){
      wrapIdFilter(ActivityStarGiftView.prototype,'update','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.SevenDayRechargeView && SevenDayRechargeView.prototype){
      var SDR=SevenDayRechargeView.prototype;
      if(typeof SDR.setView==='function' && !Object.prototype.hasOwnProperty.call(SDR,'__shj2026DataGuard')){
        SDR.__shj2026DataGuard=true;
        var origSdrSet=SDR.setView;
        SDR.setView=function(arg){
          if(!arg || !arg.data || !arg.config) return;
          return origSdrSet.apply(this,arguments);
        };
      }
      wrapIdFilter(SDR,'updateGetAward','__shj2026AwardFilter',function(){return this.sumData&&this.sumData.act_id;});
    }
    if(window.TreasureUpView && TreasureUpView.prototype){
      wrapRequireData(TreasureUpView.prototype,'updateInfo','__shj2026DataGuard',false);
      wrapIdFilter(TreasureUpView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.ActQueqiaoView && ActQueqiaoView.prototype){
      wrapRequireData(ActQueqiaoView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ActQueqiaoView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.ActFormationGetView && ActFormationGetView.prototype){
      wrapRequireData(ActFormationGetView.prototype,'getData','__shj2026DataGuard',false);
      wrapIdFilter(ActFormationGetView.prototype,'update','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.ArmbandNewView && ArmbandNewView.prototype){
      wrapRequireData(ArmbandNewView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ArmbandNewView.prototype,'updataBuy','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.QiXiOrderWindow && QiXiOrderWindow.prototype){
      var QXO=QiXiOrderWindow.prototype;
      if(typeof QXO.initView==='function' && !Object.prototype.hasOwnProperty.call(QXO,'__shj2026InitGuard')){
        QXO.__shj2026InitGuard=true;
        var origQxoInit=QXO.initView;
        QXO.initView=function(){
          var explicitId=(this.data && !this.data.tabIdx && this.data.id!=null) ? this.data.id : null;
          var res=origQxoInit.apply(this,arguments);
          if(explicitId!=null && this.data){
            this.data.id=explicitId;
            if(!this.mainId) this.mainId=(Number(explicitId)===4105102)?4105101:Number(explicitId);
          }
          return res;
        };
      }
      wrapIdFilter(QXO,'updateView','__shj2026IdGuard',function(){return this.data&&this.data.id;});
      if(typeof QXO.updateView==='function' && !Object.prototype.hasOwnProperty.call(QXO,'__shj2026TabGuard')){
        QXO.__shj2026TabGuard=true;
        var origQxoUpdView=QXO.updateView;
        QXO.updateView=function(){
          var res=origQxoUpdView.apply(this,arguments);
          if(this.config && !this.config.tab && this.eTabBar && !this.eTabBar.dataProvider && window.eui && eui.ArrayCollection){
            this.eTabBar.dataProvider=new eui.ArrayCollection([{text:'免费周卡'},{text:'豪华周卡'}]);
          }
          return res;
        };
      }
      if(typeof QXO.updateShow==='function' && !Object.prototype.hasOwnProperty.call(QXO,'__shj2026ShowGuard')){
        QXO.__shj2026ShowGuard=true;
        var origQxoShow=QXO.updateShow;
        QXO.updateShow=function(){
          if(!this.config || !this.config.label || !Array.isArray(this.tempState)) return;
          if(this.index===2 && !this.config.money_id2) this.index=1;
          return origQxoShow.apply(this,arguments);
        };
      }
      if(typeof QXO.createItem==='function' && !Object.prototype.hasOwnProperty.call(QXO,'__shj2026CreateItemGuard')){
        QXO.__shj2026CreateItemGuard=true;
        var origQxoCreate=QXO.createItem;
        QXO.createItem=function(arr, listObj, st){
          if(!Array.isArray(arr) || !listObj) return;
          return origQxoCreate.apply(this,arguments);
        };
      }
    }
    if(window.ActYouLiWindow && ActYouLiWindow.prototype){
      wrapIdFilter(ActYouLiWindow.prototype,'updateView','__shj2026IdGuard',function(){return this.act_id;});
      wrapIdFilter(ActYouLiWindow.prototype,'updateAward','__shj2026AwardFilter',function(){return this.act_id;});
    }
    if(window.ActKaiXueXianGouView && ActKaiXueXianGouView.prototype){
      var AKX=ActKaiXueXianGouView.prototype;
      wrapRequireData(AKX,'updateInfo','__shj2026DataGuard',false);
      wrapIdFilter(AKX,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
      if(typeof AKX.getXXConfLabel==='function' && !Object.prototype.hasOwnProperty.call(AKX,'__shj2026LabelFallback')){
        AKX.__shj2026LabelFallback=true;
        var origAkxLabel=AKX.getXXConfLabel;
        AKX.getXXConfLabel=function(subKey, idx){
          try{
            var r=origAkxLabel.apply(this,arguments);
            if(r!=null) return r;
          }catch(_){}
          var lbl=this.data&&this.data.config&&this.data.config.label;
          if(lbl && typeof lbl==='object'){
            if(lbl[subKey] && lbl[subKey][idx]!=null) return lbl[subKey][idx];
            if(lbl[idx] && lbl[idx].recharge_id!=null) return lbl[idx].recharge_id;
          }
          return undefined;
        };
      }
      if(typeof AKX.getData==='function' && !Object.prototype.hasOwnProperty.call(AKX,'__shj2026SingleInfoGuard')){
        AKX.__shj2026SingleInfoGuard=true;
        var origAkxGetData=AKX.getData;
        AKX.getData=function(arg){
          if(!arg || !arg.data || !Array.isArray(arg.data.infos) || arg.data.infos.length<=0) return [];
          if(arg.data.infos.length===1){
            arg={
              data:{id:arg.data.id,left_time:arg.data.left_time,infos:[{key:'sub',value:''},arg.data.infos[0]]},
              config:arg.config,main_id:arg.main_id,act_id:arg.act_id
            };
          }
          return origAkxGetData.call(this,arg);
        };
      }
    }
    if(window.DLCRechargeView && DLCRechargeView.prototype){
      wrapRequireData(DLCRechargeView.prototype,'updateInfo','__shj2026DataGuard',false);
      wrapIdFilter(DLCRechargeView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.ActivityShiLianWaterView && ActivityShiLianWaterView.prototype){
      var ASW=ActivityShiLianWaterView.prototype;
      wrapRequireData(ASW,'update','__shj2026DataGuard',false);
      if(typeof ASW.update==='function' && !Object.prototype.hasOwnProperty.call(ASW,'__shj2026ClearGroupGuard')){
        ASW.__shj2026ClearGroupGuard=true;
        var origAswUpdate=ASW.update;
        ASW.update=function(){
          if(this.groupItem && window.DisplayUtils && typeof DisplayUtils.clearItem==='function'){
            try{ DisplayUtils.clearItem(this.groupItem); }catch(_){}
          }
          return origAswUpdate.apply(this,arguments);
        };
      }
    }
    if(window.ActBlindBoxNewView && ActBlindBoxNewView.prototype){
      wrapRequireData(ActBlindBoxNewView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ActBlindBoxNewView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.EliteRecruitNewView && EliteRecruitNewView.prototype){
      wrapRequireData(EliteRecruitNewView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(EliteRecruitNewView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.XianShiSecNewAct && XianShiSecNewAct.prototype){
      wrapRequireData(XianShiSecNewAct.prototype,'updateInfo','__shj2026DataGuard',false);
    }
    if(window.AnniversaryWindow && AnniversaryWindow.prototype){
      wrapIdFilter(AnniversaryWindow.prototype,'update','__shj2026IdGuard',function(){return this.data&&this.data.id;});
    }
    if(window.ActAnniversaryWindow && ActAnniversaryWindow.prototype){
      wrapIdFilter(ActAnniversaryWindow.prototype,'setData','__shj2026IdGuard',function(){return this.data&&this.data.id;});
    }
    var w9cSingleWins=['ElkGirlWindow','ShenTongGiftWinow','ZhenBaoGiftWinow','SkinGiftBuyWindow','ChristmasCityWindow'];
    for(var w9i=0;w9i<w9cSingleWins.length;w9i++){
      var W9C=window[w9cSingleWins[w9i]];
      if(W9C && W9C.prototype){
        wrapIdFilter(W9C.prototype,'updateView','__shj2026IdGuard',function(){return this.data&&this.data.id;});
      }
    }
    if(window.ElkGirlWindow && ElkGirlWindow.prototype && typeof ElkGirlWindow.prototype.updateView==='function' && !Object.prototype.hasOwnProperty.call(ElkGirlWindow.prototype,'__shj2026ChargeGuard')){
      var EG=ElkGirlWindow.prototype;
      EG.__shj2026ChargeGuard=true;
      var origElkUpd=EG.updateView;
      EG.updateView=function(pkt){
        if(pkt && pkt.id!=null && window.Config && typeof Config.getActConfigById==='function' && typeof Config.getChargesConfigById==='function'){
          var cfg=Config.getActConfigById(pkt.id);
          if(cfg && cfg.recharge_id!=null && !Config.getChargesConfigById(cfg.recharge_id) && typeof Config.getCfg==='function'){
            var rcTbl=Config.getCfg('rechargeConfig');
            if(rcTbl && typeof rcTbl==='object'){
              var money=Number(cfg.price!=null?cfg.price:6);
              rcTbl[String(cfg.recharge_id)]={
                id:Number(cfg.recharge_id),
                name:cfg.name||'超值首充',
                money:money,
                money_wx:money,
                props:Array.isArray(cfg.award)?cfg.award:[],
                goods_name:cfg.name||'超值首充',
                goods_count:1
              };
            }
          }
        }
        return origElkUpd.apply(this,arguments);
      };
    }
    if(window.YunYouChildView && YunYouChildView.prototype){
      wrapIdFilter(YunYouChildView.prototype,'setView','__shj2026IdGuard',function(){return this.data&&this.data.id;});
      wrapIdFilter(YunYouChildView.prototype,'updateBtnState','__shj2026AwardFilter',function(){return this.data&&this.data.id;});
    }
    if(window.ActivityTargetWindow && ActivityTargetWindow.prototype){
      wrapIdFilter(ActivityTargetWindow.prototype,'update','__shj2026IdGuard',function(){return (this.data&&this.data.id!=null)?(Number(this.data.id)+99):null;});
    }
    if(window.ActFatailtyFudaiView && ActFatailtyFudaiView.prototype){
      wrapRequireData(ActFatailtyFudaiView.prototype,'updateInfo','__shj2026DataGuard',false);
    }
    if(window.ActExchangeShopView && ActExchangeShopView.prototype){
      wrapRequireData(ActExchangeShopView.prototype,'getData','__shj2026DataGuard',false);
      wrapIdFilter(ActExchangeShopView.prototype,'update','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.ActNewyearTargetView && ActNewyearTargetView.prototype){
      wrapRequireData(ActNewyearTargetView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ActNewyearTargetView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.ActivityQixiView && ActivityQixiView.prototype){
      var AQV=ActivityQixiView.prototype;
      wrapIdFilter(AQV,'updateShow','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
      if(typeof AQV.updateShow==='function' && !Object.prototype.hasOwnProperty.call(AQV,'__shj2026InfosLenGuard')){
        AQV.__shj2026InfosLenGuard=true;
        var origAqvShow=AQV.updateShow;
        AQV.updateShow=function(pkt){
          if(!pkt || !Array.isArray(pkt.infos) || pkt.infos.length<2) return;
          return origAqvShow.apply(this,arguments);
        };
      }
    }
    if(window.EliteRecruitView && EliteRecruitView.prototype){
      wrapRequireData(EliteRecruitView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(EliteRecruitView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.ActShenmoRecruitView && ActShenmoRecruitView.prototype){
      wrapRequireData(ActShenmoRecruitView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ActShenmoRecruitView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.TianJiGeCFView && TianJiGeCFView.prototype){
      var TGC=TianJiGeCFView.prototype;
      wrapIdFilter(TGC,'updateGetAward','__shj2026AwardFilter',function(){return (this.actData&&this.actData.act_id)||(this.data&&this.data.act_id);});
      wrapIdFilter(TGC,'updateActInfo','__shj2026InfoFilter',function(){return (this.actData&&this.actData.act_id)||(this.data&&this.data.act_id);},true);
    }
    if(window.ZhouNianBoxView && ZhouNianBoxView.prototype){
      var ZNB=ZhouNianBoxView.prototype;
      wrapRequireData(ZNB,'update','__shj2026DataGuard',false);
      if(typeof ZNB.updateAward==='function' && !Object.prototype.hasOwnProperty.call(ZNB,'__shj2026UseItemGuard')){
        ZNB.__shj2026UseItemGuard=true;
        var origZnbAward=ZNB.updateAward;
        ZNB.updateAward=function(pkt){
          if(!this.data || !pkt || !Array.isArray(pkt.infos)) return;
          return origZnbAward.apply(this,arguments);
        };
      }
    }
    if(window.ActivityXianMoCiFuView && ActivityXianMoCiFuView.prototype){
      var XMC=ActivityXianMoCiFuView.prototype;
      wrapRequireData(XMC,'update','__shj2026DataGuard',false);
      if(typeof XMC.updateMubiao==='function' && !Object.prototype.hasOwnProperty.call(XMC,'__shj2026TargetGuard')){
        XMC.__shj2026TargetGuard=true;
        var origXmcMob=XMC.updateMubiao;
        XMC.updateMubiao=function(targetStr){
          if(!targetStr || !this.config || !this.config.limit_target) return;
          return origXmcMob.apply(this,arguments);
        };
      }
    }
    var xypNames=['ActivityXianYuPoolView','NewXianYuPoolView'];
    for(var xyi=0;xyi<xypNames.length;xyi++){
      var XYP=window[xypNames[xyi]];
      if(XYP && XYP.prototype && typeof XYP.prototype.update==='function' && !Object.prototype.hasOwnProperty.call(XYP.prototype,'__shj2026PoolGuard')){
        (function(proto){
          proto.__shj2026PoolGuard=true;
          var origPoolUpd=proto.update;
          proto.update=function(pkt){
            if(!pkt || !Array.isArray(pkt.infos) || pkt.infos.length<=0) return;
            return origPoolUpd.apply(this,arguments);
          };
        })(XYP.prototype);
      }
    }
    if(window.ActBlindBoxView && ActBlindBoxView.prototype){
      wrapRequireData(ActBlindBoxView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ActBlindBoxView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
    }
    if(window.RedRainWindow && RedRainWindow.prototype){
      wrapIdFilter(RedRainWindow.prototype,'update','__shj2026IdGuard',function(){return this.data&&this.data.id;});
      wrapIdFilter(RedRainWindow.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&this.data.id;});
    }
    if(window.ActXHXSigninWindow && ActXHXSigninWindow.prototype){
      wrapIdFilter(ActXHXSigninWindow.prototype,'updateInfo','__shj2026IdGuard',function(){return this.act_id;});
    }
    if(window.ActZhituiView && ActZhituiView.prototype){
      wrapRequireData(ActZhituiView.prototype,'update','__shj2026DataGuard',false);
    }
    if(window.ThemeRecruitView2 && ThemeRecruitView2.prototype){
      wrapRequireData(ThemeRecruitView2.prototype,'update','__shj2026DataGuard',false);
    }
    if(window.ActBlessingWindow && ActBlessingWindow.prototype){
      wrapIdFilter(ActBlessingWindow.prototype,'update','__shj2026IdGuard',function(){return this.data&&this.data.id;});
    }
    if(window.XilaFundWindow && XilaFundWindow.prototype){
      wrapIdFilter(XilaFundWindow.prototype,'resAct','__shj2026IdGuard',function(){return this.data&&this.data.act_id;});
      wrapIdFilter(XilaFundWindow.prototype,'resGetAward','__shj2026AwardFilter',function(){return this.data&&this.data.act_id;});
      wrapRequireData(XilaFundWindow.prototype,'update','__shj2026DataGuard',false);
    }
    if(window.ChaoZhiFundSecView && ChaoZhiFundSecView.prototype){
      wrapRequireData(ChaoZhiFundSecView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ChaoZhiFundSecView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.ActMeiShanTrailView && ActMeiShanTrailView.prototype){
      wrapIdFilter(ActMeiShanTrailView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.ChengZhangTaskWindow && ChengZhangTaskWindow.prototype){
      wrapIdFilter(ChengZhangTaskWindow.prototype,'updataInfo','__shj2026IdGuard',function(){return this.actid;});
    }
    if(window.ActTianMingBaokuWindow && ActTianMingBaokuWindow.prototype){
      var TMBK=ActTianMingBaokuWindow.prototype;
      if(typeof TMBK.initView==='function' && !Object.prototype.hasOwnProperty.call(TMBK,'__shj2026InitViewGuard')){
        TMBK.__shj2026InitViewGuard=true;
        var origTmbkInitView=TMBK.initView;
        TMBK.initView=function(){
          var explicitId=this.data && (this.data.id || this.data.act_id || this.data.tabIdx);
          if(this.data && this.data.main_id==null){
            this.data.main_id=(window.ACTID && ACTID.COMMON) || 999999;
          }
          if(explicitId!=null && explicitId!==''){
            explicitId=Number(explicitId);
            if(this.actList && this.actList.length && explicitId!==3100305 && explicitId!==3100350){
              this.actList[0]=explicitId;
            }
          }
          var res=origTmbkInitView.apply(this,arguments);
          if(explicitId!=null && !isNaN(explicitId) && this.actList){
            var idx=this.actList.indexOf(explicitId);
            if(idx>=0 && this.currTabIdx!==idx && typeof this.onClick==='function'){
              this.onClick(idx);
            }
          }
          return res;
        };
      }
    }
    if(window.ActCountView && ActCountView.prototype){
      wrapIdFilter(ActCountView.prototype,'setView','__shj2026IdGuard',function(){return this.data&&this.data.id;});
      wrapIdFilter(ActCountView.prototype,'updateView','__shj2026AwardFilter',function(){return this.data&&this.data.id;});
    }
    if(window.ActShenqiTeHuiView && ActShenqiTeHuiView.prototype){
      wrapIdFilter(ActShenqiTeHuiView.prototype,'setView','__shj2026IdGuard',function(){return this.data&&this.data.id;});
    }
    var touziNames=['NewYearTouziView','NewYearTouzi2View'];
    for(var tzi=0;tzi<touziNames.length;tzi++){
      var TZ=window[touziNames[tzi]];
      if(TZ && TZ.prototype){
        wrapRequireData(TZ.prototype,'update','__shj2026DataGuard',false);
        wrapIdFilter(TZ.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
      }
    }
    if(window.NewRechargeCZWindow && NewRechargeCZWindow.prototype){
      wrapIdFilter(NewRechargeCZWindow.prototype,'update','__shj2026IdGuard',function(){return this.data&&this.data.id;});
    }
    if(window.ActMiaoBiDQView && ActMiaoBiDQView.prototype){
      wrapIdFilter(ActMiaoBiDQView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.ActYuanxiaoCardView && ActYuanxiaoCardView.prototype){
      wrapIdFilter(ActYuanxiaoCardView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.ZhongShengCardView && ZhongShengCardView.prototype){
      wrapRequireData(ZhongShengCardView.prototype,'updateInfo','__shj2026DataGuard',false);
      wrapIdFilter(ZhongShengCardView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.XuyuanTreeView && XuyuanTreeView.prototype){
      wrapIdFilter(XuyuanTreeView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.XianlvRaffleView && XianlvRaffleView.prototype){
      wrapRequireData(XianlvRaffleView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(XianlvRaffleView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.TotalConsumeTurntableView && TotalConsumeTurntableView.prototype){
      wrapRequireData(TotalConsumeTurntableView.prototype,'updateInfo','__shj2026DataGuard',false);
      wrapIdFilter(TotalConsumeTurntableView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.XianYuDiscountGiftView && XianYuDiscountGiftView.prototype){
      wrapRequireData(XianYuDiscountGiftView.prototype,'updateInfo','__shj2026DataGuard',false);
      wrapIdFilter(XianYuDiscountGiftView.prototype,'updateAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.ActivityFazhenView && ActivityFazhenView.prototype){
      wrapIdFilter(ActivityFazhenView.prototype,'updateShow','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.ActGreekGetView && ActGreekGetView.prototype){
      var GG=ActGreekGetView.prototype;
      wrapIdFilter(GG,'update','__shj2026IdGuard',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
      if(typeof GG.getData==='function' && !Object.prototype.hasOwnProperty.call(GG,'__shj2026MustNumGuard')){
        GG.__shj2026MustNumGuard=true;
        var origGgData=GG.getData;
        GG.getData=function(){
          if(this.cfgAct && this.cfgAct.must_number==null) this.cfgAct.must_number=0;
          return origGgData.apply(this,arguments);
        };
      }
    }
    if(window.ActFormationWishGetView && ActFormationWishGetView.prototype){
      wrapRequireData(ActFormationWishGetView.prototype,'update','__shj2026DataGuard',false);
      wrapIdFilter(ActFormationWishGetView.prototype,'updateGetAward','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.ActNewYearBoost && ActNewYearBoost.prototype){
      var nybIdFn=function(){return (this.data&&(this.data.id||this.data.act_id))||(window.ACTID&&ACTID.ACT_NEWYEAT_BOOST)||8014001;};
      wrapIdFilter(ActNewYearBoost.prototype,'update','__shj2026IdGuard',nybIdFn);
      wrapIdFilter(ActNewYearBoost.prototype,'sendProto','__shj2026AwardFilter',nybIdFn);
    }
    if(window.ActivityRebateXianyuView && ActivityRebateXianyuView.prototype){
      wrapIdFilter(ActivityRebateXianyuView.prototype,'onUpdateData','__shj2026AwardFilter',function(){return this.data&&(this.data.act_id||(this.data.data&&this.data.data.id));});
    }
    if(window.ActDHTreasureWindow && ActDHTreasureWindow.prototype){
      wrapIdFilter(ActDHTreasureWindow.prototype,'updataView','__shj2026IdGuard',function(){return this.act_id||(this.data&&this.data.id);});
    }
    var stdActIdFn=function(){return this.data&&(this.data.act_id||this.data.id||(this.data.data&&this.data.data.id));};
    var p2Specs=[
      ['ActBaiLianView','updateGetAward','updateInfo'],
      ['ActJingXiuView','updateGetAward','updateInfo'],
      ['ActStoneWishView','updateGetAward','update'],
      ['ActSaijiXunbaoView','updateGetAward','update'],
      ['GreekActCommonView','updateGetAward','update'],
      ['GreekActMiBaoView','updateGetAward','update'],
      ['MuBiaoTaskView','updateGetAward','updataInfo'],
      ['JiJiaAchievementView','updateGetAward','update'],
      ['ActYuanshenOrderView','updateAward','update'],
      ['YuanShenVoteView','updateGetAward',null],
      ['ActBlessView','updateAward','update'],
      ['ActYuLanHuanShuView','updateGetAward','update'],
      ['ActYuLanHuanShuNewView','updateGetAward','update'],
      ['ActXuanYuanShenMuView','updateGetAward','update'],
      ['ActLaoHuJiView','updateAward','update'],
      ['ActHuanJingTBView','updateAward','update'],
      ['ActYoujuanView','updateAward','update'],
      ['QingsiView','updateAward','update'],
      ['ActMilinView','updateGetAward','update'],
      ['ActNewYearDepositView','onUpdateData',null],
      ['ActHuiLiuSigianView','updateGetAward','update'],
      ['ActQiChengSigianView','updateAward','update'],
      ['ActWishFuDaiView','updateGetAward','update'],
      ['ActFishFastView','updateAward',null],
      ['LiveWindow','updateAward',null],
      ['ActLuckSommonWindow','update',null],
      ['ActPartnerSelectView','updateGetAward','updateInfo'],
      ['CaiLiaoTeQuanNewView','updateGetAward','updateInfo'],
      ['ActivityShiLianWaterView',null,'update'],
      ['ActOtherworldView','update','getData']
    ];
    for(var p2i=0;p2i<p2Specs.length;p2i++){
      var sp=p2Specs[p2i], C=window[sp[0]];
      if(!C || !C.prototype) continue;
      if(sp[1]) wrapIdFilter(C.prototype,sp[1],'__shj2026AwardFilter',stdActIdFn);
      if(sp[2]) wrapRequireData(C.prototype,sp[2],'__shj2026DataGuard',false);
    }
    if(window.ActXuKongView && ActXuKongView.prototype){
      wrapIdFilter(ActXuKongView.prototype,'updateGetAward','__shj2026AwardFilter',stdActIdFn);
      wrapIdFilter(ActXuKongView.prototype,'update','__shj2026IdGuard',stdActIdFn);
      wrapRequireData(ActXuKongView.prototype,'update','__shj2026DataGuard',false);
    }
    if(window.YuanShenVoteGetView && YuanShenVoteGetView.prototype){
      wrapIdFilter(YuanShenVoteGetView.prototype,'update','__shj2026IdGuard',stdActIdFn);
    }
    if(window.ActTianGeGetView && ActTianGeGetView.prototype){
      wrapIdFilter(ActTianGeGetView.prototype,'updateResHandler','__shj2026AwardFilter',stdActIdFn);
      wrapIdFilter(ActTianGeGetView.prototype,'update','__shj2026IdGuard',stdActIdFn);
    }
    if(window.ZhuluWindow && ZhuluWindow.prototype){
      wrapIdFilter(ZhuluWindow.prototype,'onActivityInfo','__shj2026IdGuard',function(){return this.data&&this.data.id;});
    }
    if(window.ActShenQiBossWindow && ActShenQiBossWindow.prototype){
      wrapIdFilter(ActShenQiBossWindow.prototype,'setData','__shj2026IdGuard',function(){return this.act_id||(this.data&&this.data.id);},true);
    }
    if(window.ZhiZunRechargeDevWindow && ZhiZunRechargeDevWindow.prototype){
      wrapIdFilter(ZhiZunRechargeDevWindow.prototype,'update','__shj2026IdGuard',function(){return this.data&&this.data.id;});
    }
    if(window.NewRechargeWindow && NewRechargeWindow.prototype){
      wrapIdFilter(NewRechargeWindow.prototype,'update','__shj2026IdGuard',function(){return this.data&&this.data.id;});
    }
    installModuleLayerGuard();
    if(window.LiveWindow && LiveWindow.prototype){
      var LWP=LiveWindow.prototype;
      wrapIdFilter(LWP,'update','__shj2026IdGuard',stdActIdFn);
      if(typeof LWP.updateInfo==='function' && !Object.prototype.hasOwnProperty.call(LWP,'__shj2026LiveInfoGuard')){
        LWP.__shj2026LiveInfoGuard=true;
        var origLwInfo=LWP.updateInfo;
        LWP.updateInfo=function(infos){
          if(!this.config && window.Config && typeof Config.getActConfigById==='function'){
            var lwId=stdActIdFn.call(this);
            if(lwId) this.config=Config.getActConfigById(lwId);
          }
          if(Array.isArray(infos) && this.config && this.config.picture && typeof this.config.picture==='object'){
            var picKeys=Object.keys(this.config.picture).sort(function(a,b){return Number(a)-Number(b);});
            if(picKeys.length){
              for(var lwi=0;lwi<infos.length;lwi++){
                if(infos[lwi] && infos[lwi].key==='day' && !Object.prototype.hasOwnProperty.call(this.config.picture,String(infos[lwi].value))){
                  infos[lwi]={key:'day',value:String(picKeys[0])};
                }
              }
            }
          }
          return origLwInfo.apply(this,arguments);
        };
      }
    }
    if(window.DayWelfareSecView && DayWelfareSecView.prototype && typeof DayWelfareSecView.prototype.updateInfo==='function' && !Object.prototype.hasOwnProperty.call(DayWelfareSecView.prototype,'__shj2026Libao2Guard')){
      var DWSV=DayWelfareSecView.prototype;
      DWSV.__shj2026Libao2Guard=true;
      var origDwUpd=DWSV.updateInfo;
      DWSV.updateInfo=function(){
        if(!this.data || !Array.isArray(this.data.infos) || !this.data.infos.length) return;
        if(window.Config && Config.configMap && Config.configMap.welfareConfig) mergeWelfareLibao2(Config.configMap.welfareConfig);
        return origDwUpd.apply(this,arguments);
      };
    }
    if(window.ActBowlView && ActBowlView.prototype && typeof ActBowlView.prototype.updateInfo==='function' && !Object.prototype.hasOwnProperty.call(ActBowlView.prototype,'__shj2026DataGuard')){
      var ABW=ActBowlView.prototype;
      ABW.__shj2026DataGuard=true;
      var origAbwUpd=ABW.updateInfo;
      ABW.updateInfo=function(pkt){
        if(!this.data || !this.data.data || !this.data.config) return;
        if(pkt!=null){
          var exp=stdActIdFn.call(this);
          if(exp==null || exp==='' || Number(pkt.id)!==Number(exp)) return;
        }
        return origAbwUpd.apply(this,arguments);
      };
    }
    if(window.ActYuanShenPreheatWindow && ActYuanShenPreheatWindow.prototype && typeof ActYuanShenPreheatWindow.prototype.updateView==='function' && !Object.prototype.hasOwnProperty.call(ActYuanShenPreheatWindow.prototype,'__shj2026DataGuard')){
      var YSP=ActYuanShenPreheatWindow.prototype;
      YSP.__shj2026DataGuard=true;
      var origYspUpd=YSP.updateView;
      YSP.updateView=function(){if(!this.data) return; return origYspUpd.apply(this,arguments);};
    }
    if(window.XianShiGiftView && XianShiGiftView.prototype){
      var XSG=XianShiGiftView.prototype;
      var ensureXsgCfg=function(cfg,actId){
        if(!cfg || typeof cfg!=='object') return;
        if(!cfg.topup && cfg.recharge_id && typeof cfg.recharge_id==='object' && !Array.isArray(cfg.recharge_id)){
          var od=Number((window.GameCache && GameCache.RoleCache && GameCache.RoleCache.openDay) || 1);
          var picked=null, fallback=null;
          var rKeys=Object.keys(cfg.recharge_id);
          for(var ri=0;ri<rKeys.length;ri++){
            var rk=rKeys[ri], rv=Number(cfg.recharge_id[rk]);
            if(!rv) continue;
            if(fallback==null) fallback=rv;
            var rm=String(rk).match(/^(\d+)\s*-\s*(\d+)$/);
            if(rm && od>=Number(rm[1]) && od<=Number(rm[2])){ picked=rv; break; }
            if(String(od)===String(rk)){ picked=rv; break; }
          }
          if(picked!=null || fallback!=null) cfg.topup=picked!=null?picked:fallback;
        }
        var cid=cfg.topup||actId;
        var charge=cid && window.Config && typeof Config.getChargesConfigById==='function' ? Config.getChargesConfigById(cid) : null;
        if(!Array.isArray(cfg.goods)){
          cfg.goods=(charge && Array.isArray(charge.props)) ? charge.props : [];
        }
        if(cfg.price==null){
          cfg.price=(charge && charge.money!=null) ? charge.money : 0;
        }
      };
      wrapIdFilter(XSG,'updateGetAward','__shj2026AwardFilter',stdActIdFn);
      if(typeof XSG.initData==='function' && !Object.prototype.hasOwnProperty.call(XSG,'__shj2026InitCfg')){
        XSG.__shj2026InitCfg=true;
        var origXsgInit=XSG.initData;
        XSG.initData=function(d){
          if(d && d.config) ensureXsgCfg(d.config, d.act_id||(d.data&&d.data.id));
          return origXsgInit.apply(this,arguments);
        };
      }
      if(typeof XSG.update==='function' && !Object.prototype.hasOwnProperty.call(XSG,'__shj2026DataGuard')){
        XSG.__shj2026DataGuard=true;
        var origXsgUpd=XSG.update;
        XSG.update=function(){
          if(!this.data || !this.data.data || !this.data.config) return;
          ensureXsgCfg(this.data.config, this.data.act_id||this.data.data.id);
          return origXsgUpd.apply(this,arguments);
        };
      }
    }
    if(window.RdManager && RdManager.prototype && typeof RdManager.prototype.registerBtn==='function' && !Object.prototype.hasOwnProperty.call(RdManager.prototype,'__shj2026RdGuard')){
      var RDM=RdManager.prototype;
      RDM.__shj2026RdGuard=true;
      var origRegBtn=RDM.registerBtn;
      RDM.registerBtn=function(rdId){
        if(rdId!=null && Number(rdId)!==104081011 && window.Config && typeof Config.getRedDotConfigById==='function' && !Config.getRedDotConfigById(rdId)){
          return;
        }
        return origRegBtn.apply(this,arguments);
      };
    }
    if(window.GlobalUtils){
      if(typeof GlobalUtils.getIdType==='function' && !GlobalUtils.__shj2026PlaceholderTypeGuard){
        GlobalUtils.__shj2026PlaceholderTypeGuard=true;
        var origGetIdType=GlobalUtils.getIdType;
        GlobalUtils.getIdType=function(cid){
          if(Number(cid)===900000000){
            return (window.ID_TYPE && ID_TYPE.MATERIAL) || '201';
          }
          return origGetIdType.apply(this,arguments);
        };
      }
      if(typeof GlobalUtils.getConfigByCid==='function' && !GlobalUtils.__shj2026PlaceholderCidGuard){
        GlobalUtils.__shj2026PlaceholderCidGuard=true;
        var origGetCidCfg=GlobalUtils.getConfigByCid;
        GlobalUtils.getConfigByCid=function(cid){
          if(Number(cid)===900000000){
            var item=window.Config && typeof Config.getItemConfigByKey==='function' ? Config.getItemConfigByKey(900000000) : null;
            if(item && item.id) return item;
            var tpl=window.Config && typeof Config.getItemConfigByKey==='function' ? (Config.getItemConfigByKey(201600500)||Config.getItemConfigByKey(201600501)) : null;
            return {
              id:900000000,
              name:'心愿法阵碎片',
              icon:(tpl&&tpl.icon)||201600500,
              quality:(tpl&&tpl.quality)||5,
              type:(tpl&&tpl.type)||5,
              effect:(tpl&&tpl.effect)||1,
              dec:(tpl&&tpl.dec)||'天工开物自选心愿占位道具'
            };
          }
          return origGetCidCfg.apply(this,arguments);
        };
      }
      if(typeof GlobalUtils.getIconURLById==='function' && !GlobalUtils.__shj2026PlaceholderIconGuard){
        GlobalUtils.__shj2026PlaceholderIconGuard=true;
        var origGetIconCid=GlobalUtils.getIconURLById;
        GlobalUtils.getIconURLById=function(cid,ext,idType){
          if(Number(cid)===900000000){
            return origGetIconCid.call(this,201600500,ext);
          }
          if(String(idType)==='900'){
            return origGetIconCid.call(this,cid,ext);
          }
          return origGetIconCid.apply(this,arguments);
        };
      }
    }
    if(window.ColorTagView && ColorTagView.prototype){
      var colTagId=function(){return (window.ACTID && ACTID.COLORTAG) || 8800002;};
      wrapIdFilter(ColorTagView.prototype,'setView','__shj2026IdGuard',colTagId);
      wrapIdFilter(ColorTagView.prototype,'updateAward','__shj2026AwardFilter',colTagId);
    }
    if(window.CollectGiftView && CollectGiftView.prototype){
      var colGiftId=function(){return (window.ACTID && ACTID.COLLECTGIFT) || 8800003;};
      wrapIdFilter(CollectGiftView.prototype,'setView','__shj2026IdGuard',colGiftId);
      wrapIdFilter(CollectGiftView.prototype,'updateAward','__shj2026AwardFilter',colGiftId);
    }
    if(window.WXShouChangView && WXShouChangView.prototype){
      wrapRequireData(WXShouChangView.prototype,'updateInfo','__shj2026DataGuard',false);
      wrapIdFilter(WXShouChangView.prototype,'updateAward','__shj2026AwardFilter',stdActIdFn);
    }
    if(window.WeChatShareActView1 && WeChatShareActView1.prototype){
      wrapIdFilter(WeChatShareActView1.prototype,'updateGetAward','__shj2026AwardFilter',stdActIdFn);
    }
    if(window.ActivityShenDianWindow && ActivityShenDianWindow.prototype){
      wrapIdFilter(ActivityShenDianWindow.prototype,'resAct','__shj2026IdGuard',function(){return (this.param && this.param.act_id) || (this.data && (this.data.act_id || this.data.id));});
    }
    if(window.ActivityOpenView && ActivityOpenView.prototype && typeof ActivityOpenView.prototype.update==='function' && !Object.prototype.hasOwnProperty.call(ActivityOpenView.prototype,'__shj2026ServerDefaultGuard')){
      var AOV=ActivityOpenView.prototype;
      AOV.__shj2026ServerDefaultGuard=true;
      var origAovUpd=AOV.update;
      AOV.update=function(){
        if(!this.data || !this.data.data || !this.data.config) return;
        var cfg=this.data.config;
        if(!cfg.label && cfg.server_default && cfg[cfg.server_default] && typeof cfg[cfg.server_default]==='object'){
          cfg.label=cfg[cfg.server_default];
        }
        return origAovUpd.apply(this,arguments);
      };
    }
    if(window.RankComp && RankComp.prototype){
      var RCP=RankComp.prototype;
      var fillKaoGuMainId=function(item){
        if(!item || item.mainId!=null) return;
        var rt=window.RANK_TYPE;
        if(rt && (item.rankType===rt.KAOGU_PERSON || item.rankType===rt.KAOGU_GUILD)){
          item.mainId=(window.GameCache && GameCache.KaoGuCache && GameCache.KaoGuCache.actId) || 4500702;
        }
      };
      if(typeof RCP.setTabData==='function' && !Object.prototype.hasOwnProperty.call(RCP,'__shj2026KaoGuMainIdGuard')){
        RCP.__shj2026KaoGuMainIdGuard=true;
        var origRcTabs=RCP.setTabData;
        RCP.setTabData=function(tabs){
          if(Array.isArray(tabs)){
            for(var ti=0;ti<tabs.length;ti++) fillKaoGuMainId(tabs[ti]);
          }
          return origRcTabs.apply(this,arguments);
        };
      }
      if(typeof RCP.getAwards==='function' && !Object.prototype.hasOwnProperty.call(RCP,'__shj2026KaoGuAwardsGuard')){
        RCP.__shj2026KaoGuAwardsGuard=true;
        var origRcAwards=RCP.getAwards;
        RCP.getAwards=function(){
          fillKaoGuMainId(this._curData);
          if(this._curData && window.RANK_TYPE && (this._curType===RANK_TYPE.KAOGU_PERSON || this._curType===RANK_TYPE.KAOGU_GUILD)){
            var mid=this._curData.mainId;
            var cfg=mid!=null && window.Config && typeof Config.getActTypeXXConfigkey==='function' ? Config.getActTypeXXConfigkey(mid,'act'+mid+'_config') : null;
            if(!cfg || !cfg.ranking_id) return null;
          }
          return origRcAwards.apply(this,arguments);
        };
      }
    }
    if(window.ActSpringPVEView && ActSpringPVEView.prototype && typeof ActSpringPVEView.prototype.clickPass==='function' && !Object.prototype.hasOwnProperty.call(ActSpringPVEView.prototype,'__shj2026ClickPassGuard')){
      var ASPV=ActSpringPVEView.prototype;
      ASPV.__shj2026ClickPassGuard=true;
      var origAspvClick=ASPV.clickPass;
      ASPV.clickPass=function(t){
        var passArg=t;
        if(passArg && typeof passArg==='object'){
          var cfgAll=this.cfgPassAll;
          var cand=(Number(this.nowPassID)||0)+1;
          if(cfgAll && !cfgAll[cand]){
            var posItem=this.posArr && this.posArr[this.move_inex];
            if(posItem && posItem.idx!=null && cfgAll[posItem.idx]){
              cand=Number(posItem.idx);
            } else if(this.nowPassID!=null && cfgAll[this.nowPassID]){
              cand=Number(this.nowPassID);
            } else {
              var pKeys=this.passList ? Object.keys(this.passList) : Object.keys(cfgAll);
              cand=pKeys.length ? Number(pKeys[0]) : cand;
            }
          }
          passArg=cand;
        }
        if(passArg==null || (this.cfgPassAll && !this.cfgPassAll[passArg])) return;
        return origAspvClick.call(this,passArg);
      };
    }
    if(window.McSprite && McSprite.prototype && typeof McSprite.prototype.updateMc==='function' && !Object.prototype.hasOwnProperty.call(McSprite.prototype,'__shj2026FashionMcGuard')){
      var MSP=McSprite.prototype;
      MSP.__shj2026FashionMcGuard=true;
      var origUpdateMc=MSP.updateMc;
      MSP.updateMc=function(mcName,force){
        var s=mcName==null?'':String(mcName);
        if(/^1800[235]011(_|$)/.test(s)){
          var rm=(window.URLManager && URLManager.resourceMap) || {};
          var stem=s.split('_')[0];
          var ver=(window.URLManager && typeof URLManager.getUrlVerTagWithItemName==='function') ? (URLManager.getUrlVerTagWithItemName('action2/'+stem)||'') : '';
          if(!Object.keys(rm).length || !Object.prototype.hasOwnProperty.call(rm,'/action2/'+stem+ver+'/'+s+'_tex.png')){
            var mapped=s.replace(/^1800[235]011/,'18001011');
            return origUpdateMc.call(this,mapped,force);
          }
        }
        return origUpdateMc.apply(this,arguments);
      };
    }
    if(window.FashionMainWindow && FashionMainWindow.prototype && typeof FashionMainWindow.prototype.updateViewFun==='function' && !Object.prototype.hasOwnProperty.call(FashionMainWindow.prototype,'__shj2026DataGuard')){
      FashionMainWindow.prototype.__shj2026DataGuard=true;
      var origFmwUpd=FashionMainWindow.prototype.updateViewFun;
      FashionMainWindow.prototype.updateViewFun=function(vo){
        if(!vo || !vo.upstarCfg || !vo.sameCfg) return;
        return origFmwUpd.apply(this,arguments);
      };
    }
    if(window.ShenBingView && ShenBingView.prototype && typeof ShenBingView.prototype.updataView==='function' && !Object.prototype.hasOwnProperty.call(ShenBingView.prototype,'__shj2026DataGuard')){
      ShenBingView.prototype.__shj2026DataGuard=true;
      var origSbvUpd=ShenBingView.prototype.updataView;
      ShenBingView.prototype.updataView=function(){
        if(!this.partnerVO || !this.cuid) return;
        return origSbvUpd.apply(this,arguments);
      };
    }
    if(window.MagicalWindow && MagicalWindow.prototype && typeof MagicalWindow.prototype.initData==='function' && !Object.prototype.hasOwnProperty.call(MagicalWindow.prototype,'__shj2026DataGuard')){
      MagicalWindow.prototype.__shj2026DataGuard=true;
      var origMwInit=MagicalWindow.prototype.initData;
      MagicalWindow.prototype.initData=function(){
        if(!this.data) return;
        return origMwInit.apply(this,arguments);
      };
    }
    if(window.QQYqsWindow && QQYqsWindow.prototype && typeof QQYqsWindow.prototype.onResBind==='function' && !Object.prototype.hasOwnProperty.call(QQYqsWindow.prototype,'__shj2026BindGuard')){
      QQYqsWindow.prototype.__shj2026BindGuard=true;
      var origYqsBind=QQYqsWindow.prototype.onResBind;
      QQYqsWindow.prototype.onResBind=function(t){
        if(!t) return;
        return origYqsBind.apply(this,arguments);
      };
    }
    if(window.NewXianmaiBuild && NewXianmaiBuild.prototype && typeof NewXianmaiBuild.prototype.updateData==='function' && !Object.prototype.hasOwnProperty.call(NewXianmaiBuild.prototype,'__shj2026GradeGuard')){
      NewXianmaiBuild.prototype.__shj2026GradeGuard=true;
      var origXmbUpd=NewXianmaiBuild.prototype.updateData;
      NewXianmaiBuild.prototype.updateData=function(city){
        if(city && typeof city==='object'){
          var g=Number(city.grade);
          if(!(g>=1 && g<=5)) city.grade=Math.max(1,Math.min(5,Math.floor(g)||1));
        }
        return origXmbUpd.apply(this,arguments);
      };
    }
    if(window.NewXianmaiDetailView && NewXianmaiDetailView.prototype && typeof NewXianmaiDetailView.prototype.updateShow==='function' && !Object.prototype.hasOwnProperty.call(NewXianmaiDetailView.prototype,'__shj2026GradeGuard')){
      NewXianmaiDetailView.prototype.__shj2026GradeGuard=true;
      var origXmdUpd=NewXianmaiDetailView.prototype.updateShow;
      NewXianmaiDetailView.prototype.updateShow=function(){
        if(this.data && typeof this.data==='object'){
          var g=Number(this.data.grade);
          if(!(g>=1 && g<=5)) this.data.grade=Math.max(1,Math.min(5,Math.floor(g)||1));
        }
        return origXmdUpd.apply(this,arguments);
      };
    }
    if(window.PantheonPassMod && PantheonPassMod.prototype && !Object.prototype.hasOwnProperty.call(PantheonPassMod.prototype,'__shj2026PassModGuard')){
      var PPM=PantheonPassMod.prototype;
      PPM.__shj2026PassModGuard=true;
      PPM.initShow=function(){
        var self=this;
        var baseProto=Object.getPrototypeOf(PPM);
        if(baseProto && typeof baseProto.initShow==='function') baseProto.initShow.call(self);
        if(self.btnFight && typeof self.btnFight.addClickListener==='function'){
          self.btnFight.addClickListener(self.onClickFn,self,'btnFight');
        }
        if(window.TimerUtils && TimerUtils.instance && typeof TimerUtils.instance.doTimer==='function'){
          TimerUtils.instance.doTimer(100,1,function(){
            if(self && self.data && self.data.id!=null && typeof self.registerComponent==='function'){
              self.registerComponent('PantheonPassMod.btnFight'+self.data.id,self.btnFight);
            }
          },self);
        }
      };
      if(typeof PPM.onDataChanged==='function'){
        var origPpmData=PPM.onDataChanged;
        PPM.onDataChanged=function(){
          if(!this.data || this.data.pass==null || this.data.id==null) return;
          return origPpmData.apply(this,arguments);
        };
      }
      if(typeof PPM.onClickFn==='function'){
        var origPpmClick=PPM.onClickFn;
        PPM.onClickFn=function(){
          if(!this.data) return;
          return origPpmClick.apply(this,arguments);
        };
      }
    }
    if(window.FormationWindow && FormationWindow.prototype && typeof FormationWindow.prototype.initView==='function' && !Object.prototype.hasOwnProperty.call(FormationWindow.prototype,'__shj2026InitDataGuard')){
      FormationWindow.prototype.__shj2026InitDataGuard=true;
      var origFwInit=FormationWindow.prototype.initView;
      FormationWindow.prototype.initView=function(){
        if(!this.data) this.data={idx:0};
        return origFwInit.apply(this,arguments);
      };
    }
    if(window.FormationMainWindow && FormationMainWindow.prototype && typeof FormationMainWindow.prototype.updateView==='function' && !Object.prototype.hasOwnProperty.call(FormationMainWindow.prototype,'__shj2026DataGuard')){
      FormationMainWindow.prototype.__shj2026DataGuard=true;
      var origFmwView=FormationMainWindow.prototype.updateView;
      FormationMainWindow.prototype.updateView=function(t){
        if(!t || !t.cfgStar) return;
        return origFmwView.apply(this,arguments);
      };
    }
    if(window.CoupleShenmoWindow && CoupleShenmoWindow.prototype && typeof CoupleShenmoWindow.prototype.updateInfo==='function' && !Object.prototype.hasOwnProperty.call(CoupleShenmoWindow.prototype,'__shj2026DataGuard')){
      CoupleShenmoWindow.prototype.__shj2026DataGuard=true;
      var origCswUpd=CoupleShenmoWindow.prototype.updateInfo;
      CoupleShenmoWindow.prototype.updateInfo=function(t){
        if(!t || !this.data || !this.data.skin_id) return;
        var cp=window.GameCache && GameCache.XianLvCache && typeof GameCache.XianLvCache.getCoupleById==='function' ? GameCache.XianLvCache.getCoupleById(this.data.skin_id) : null;
        if(!cp) return;
        return origCswUpd.apply(this,arguments);
      };
    }
    if(window.FszcMapWindow && FszcMapWindow.prototype && typeof FszcMapWindow.prototype.initView==='function' && !Object.prototype.hasOwnProperty.call(FszcMapWindow.prototype,'__shj2026InitDataGuard')){
      FszcMapWindow.prototype.__shj2026InitDataGuard=true;
      var origFszcMapInit=FszcMapWindow.prototype.initView;
      FszcMapWindow.prototype.initView=function(){
        if(!this.data) this.data={viewArea:{x:0,y:0,width:720,height:1280},areaId:1,myInfo:null};
        else if(!this.data.viewArea) this.data.viewArea={x:0,y:0,width:720,height:1280};
        return origFszcMapInit.apply(this,arguments);
      };
    }
    if(window.ActivityCalendarWindow && ActivityCalendarWindow.prototype && typeof ActivityCalendarWindow.prototype.update==='function' && !Object.prototype.hasOwnProperty.call(ActivityCalendarWindow.prototype,'__shj2026CalendarGuard')){
      ActivityCalendarWindow.prototype.__shj2026CalendarGuard=true;
      var origAcUpd=ActivityCalendarWindow.prototype.update;
      ActivityCalendarWindow.prototype.update=function(pkt){
        if(!this.data || !this.data.id) return;
        if(pkt && pkt.id!=null && Number(pkt.id)!==Number(this.data.id)) return;
        return origAcUpd.apply(this,arguments);
      };
    }
    if(window.PartnerTrainingJCWindow && PartnerTrainingJCWindow.prototype && typeof PartnerTrainingJCWindow.prototype.initView==='function' && !Object.prototype.hasOwnProperty.call(PartnerTrainingJCWindow.prototype,'__shj2026DataGuard')){
      PartnerTrainingJCWindow.prototype.__shj2026DataGuard=true;
      var origPtjcInit=PartnerTrainingJCWindow.prototype.initView;
      PartnerTrainingJCWindow.prototype.initView=function(){
        if(!this.data || !this.data.vo) return;
        return origPtjcInit.apply(this,arguments);
      };
    }
    if(window.ShenMoDaoBossItem && ShenMoDaoBossItem.prototype && typeof ShenMoDaoBossItem.prototype.onDataChanged==='function' && !Object.prototype.hasOwnProperty.call(ShenMoDaoBossItem.prototype,'__shj2026DataGuard')){
      ShenMoDaoBossItem.prototype.__shj2026DataGuard=true;
      var origSmdbData=ShenMoDaoBossItem.prototype.onDataChanged;
      ShenMoDaoBossItem.prototype.onDataChanged=function(){
        if(!this.data || !Array.isArray(this.data) || !window.Config || typeof Config.getDevilWayConfig!=='function') return;
        var bossMap=Config.getDevilWayConfig('boss');
        if(!bossMap || !bossMap[this.data[0]]) return;
        return origSmdbData.apply(this,arguments);
      };
    }
    if(window.RankMainWindow && RankMainWindow.prototype && !Object.prototype.hasOwnProperty.call(RankMainWindow.prototype,'__shj2026DataGuard')){
      var RMW=RankMainWindow.prototype;
      RMW.__shj2026DataGuard=true;
      ['updateShow','updateShenQiMain','updateCoupleMain'].forEach(function(fn){
        if(typeof RMW[fn]==='function'){
          var origRmwFn=RMW[fn];
          RMW[fn]=function(t){
            if(!t) return;
            return origRmwFn.apply(this,arguments);
          };
        }
      });
    }
    if(window.BuyVipSecWindow && BuyVipSecWindow.prototype && typeof BuyVipSecWindow.prototype.updateTequan==='function' && !Object.prototype.hasOwnProperty.call(BuyVipSecWindow.prototype,'__shj2026TequanGuard')){
      BuyVipSecWindow.prototype.__shj2026TequanGuard=true;
      var origBvsTequan=BuyVipSecWindow.prototype.updateTequan;
      BuyVipSecWindow.prototype.updateTequan=function(pkt){
        if(!pkt || !Array.isArray(pkt.infos) || !pkt.infos[0]) return;
        var preg=(window.Config && typeof Config.getWelfareConfigByKey==='function') ? Config.getWelfareConfigByKey('prerogative') : null;
        var shopMap=preg && preg.shop;
        if(!shopMap || typeof shopMap!=='object') return;
        if(typeof pkt.get_count==='string' && pkt.get_count.length){
          var filtered=pkt.get_count.split('_').filter(function(seg){
            if(!seg) return false;
            var uid=seg.split('#')[0];
            return Boolean(uid && Object.prototype.hasOwnProperty.call(shopMap,uid) && shopMap[uid]);
          }).join('_');
          if(filtered!==pkt.get_count){
            pkt={infos:pkt.infos,get_count:filtered,success:pkt.success};
          }
        }
        return origBvsTequan.call(this,pkt);
      };
    }
    if(window.TowerBattleSceneWindow && TowerBattleSceneWindow.prototype && typeof TowerBattleSceneWindow.prototype.removeEvents==='function' && !Object.prototype.hasOwnProperty.call(TowerBattleSceneWindow.prototype,'__shj2026RemoveEventsGuard')){
      TowerBattleSceneWindow.prototype.__shj2026RemoveEventsGuard=true;
      var origTbswRemove=TowerBattleSceneWindow.prototype.removeEvents;
      TowerBattleSceneWindow.prototype.removeEvents=function(){
        if(this.player && this.btnGroup && window.StageUtils && StageUtils.curStage){
          return origTbswRemove.apply(this,arguments);
        }
        var tev=window.egret && egret.TouchEvent;
        if(tev && this.player && typeof this.player.removeEventListener==='function'){
          this.player.removeEventListener(tev.TOUCH_BEGIN,this.onTouchBegin,this);
        }
        if(tev && window.StageUtils && StageUtils.curStage && typeof StageUtils.curStage.removeEventListener==='function'){
          StageUtils.curStage.removeEventListener(tev.TOUCH_MOVE,this.onTouchMove,this);
          StageUtils.curStage.removeEventListener(tev.TOUCH_END,this.onTouchEnd,this);
        }
        if(tev && this.btnGroup && typeof this.btnGroup.removeEventListener==='function'){
          this.btnGroup.removeEventListener(tev.TOUCH_TAP,this.onRectClick,this);
        }
      };
    }
    if(window.HolyBeastMainWindow && HolyBeastMainWindow.prototype && !Object.prototype.hasOwnProperty.call(HolyBeastMainWindow.prototype,'__shj2026W22Guard')){
      var HB=HolyBeastMainWindow.prototype;
      HB.__shj2026W22Guard=true;
      if(typeof HB.updateView==='function'){
        var origHbUpd=HB.updateView;
        HB.updateView=function(t){
          if(!t || !t.cfgStar) return;
          return origHbUpd.apply(this,arguments);
        };
      }
      if(typeof HB.onClickFn==='function'){
        var origHbClk=HB.onClickFn;
        HB.onClickFn=function(t){
          if(!this.info && (t==='btn' || t==='back')) return;
          return origHbClk.apply(this,arguments);
        };
      }
    }
    if(window.SoulMainWindow && SoulMainWindow.prototype && !Object.prototype.hasOwnProperty.call(SoulMainWindow.prototype,'__shj2026W22Guard')){
      var SMW=SoulMainWindow.prototype;
      SMW.__shj2026W22Guard=true;
      if(typeof SMW.updataSoulList==='function'){
        var origSmwList=SMW.updataSoulList;
        SMW.updataSoulList=function(){
          var gc=window.GameCache && GameCache.SoulCache;
          if(!gc || !Array.isArray(gc.SoulList) || !gc.SoulList.length){
            this.itemAllList=[];
            if(typeof this.addContent==='function') this.addContent([],!this.currChooseData);
            return;
          }
          return origSmwList.apply(this,arguments);
        };
      }
      if(typeof SMW.updateChooseItem==='function'){
        var origSmwChoose=SMW.updateChooseItem;
        SMW.updateChooseItem=function(t){
          if(!t || !t.data || !Array.isArray(this.itemAllList) || !this.itemAllList.length) return;
          return origSmwChoose.apply(this,arguments);
        };
      }
      var smwNeedData=['updateView','updateUnlock','updateSkill'];
      for(var smi=0;smi<smwNeedData.length;smi++){
        (function(mn){
          if(typeof SMW[mn]==='function'){
            var origFn=SMW[mn];
            SMW[mn]=function(){
              if(!this.currChooseData) return;
              return origFn.apply(this,arguments);
            };
          }
        })(smwNeedData[smi]);
      }
    }
    if(window.HouseTempWindow && HouseTempWindow.prototype && !Object.prototype.hasOwnProperty.call(HouseTempWindow.prototype,'__shj2026W22Guard')){
      var HTW=HouseTempWindow.prototype;
      HTW.__shj2026W22Guard=true;
      if(typeof HTW.onTouchEnd==='function'){
        var origHtwEnd=HTW.onTouchEnd;
        HTW.onTouchEnd=function(t){
          if(!t || !t.target || !this['img'+t.target.name]) return;
          return origHtwEnd.apply(this,arguments);
        };
      }
    }
    if(window.TuJianPartnerShowWindow && TuJianPartnerShowWindow.prototype && !Object.prototype.hasOwnProperty.call(TuJianPartnerShowWindow.prototype,'__shj2026W22Guard')){
      var TJPS=TuJianPartnerShowWindow.prototype;
      TJPS.__shj2026W22Guard=true;
      var origTjpsData=TJPS.initData, origTjpsView=TJPS.initView;
      if(typeof origTjpsData==='function'){
        TJPS.initData=function(){ if(!this.data) return; return origTjpsData.apply(this,arguments); };
      }
      if(typeof origTjpsView==='function'){
        TJPS.initView=function(){ if(!this.data) return; return origTjpsView.apply(this,arguments); };
      }
    }
    if(window.DianFengWindow1 && DianFengWindow1.prototype && !Object.prototype.hasOwnProperty.call(DianFengWindow1.prototype,'__shj2026W22Guard')){
      var DFW=DianFengWindow1.prototype;
      DFW.__shj2026W22Guard=true;
      if(typeof DFW.updateCurreny==='function'){
        var origDfwCur=DFW.updateCurreny;
        DFW.updateCurreny=function(){
          var e=this.dianfengConfig;
          if(!e || !e.recruit_cost || !e.recruit_cost_10) return;
          return origDfwCur.apply(this,arguments);
        };
      }
      if(typeof DFW.removeEvents==='function'){
        var origDfwRem=DFW.removeEvents;
        DFW.removeEvents=function(){
          if(!this.campGroup) return;
          return origDfwRem.apply(this,arguments);
        };
      }
    }
    if(window.LadderRaceWindow && LadderRaceWindow.prototype && !Object.prototype.hasOwnProperty.call(LadderRaceWindow.prototype,'__shj2026W22Guard')){
      var LRW=LadderRaceWindow.prototype;
      LRW.__shj2026W22Guard=true;
      var lrwNeed=['updateCount','updateBuy','updateTime'];
      for(var lri=0;lri<lrwNeed.length;lri++){
        (function(mn){
          if(typeof LRW[mn]==='function'){
            var origFn=LRW[mn];
            LRW[mn]=function(){
              if(!this.data || !this.config) return;
              return origFn.apply(this,arguments);
            };
          }
        })(lrwNeed[lri]);
      }
      if(typeof LRW.removeEvents==='function'){
        var origLrwRem=LRW.removeEvents;
        LRW.removeEvents=function(){
          if(window.TimerUtils && TimerUtils.instance && typeof TimerUtils.instance.remove==='function') TimerUtils.instance.remove(this);
          if(this.eCheck) return origLrwRem.apply(this,arguments);
        };
      }
    }
    if(window.NewWorldSportsWindow && NewWorldSportsWindow.prototype && !Object.prototype.hasOwnProperty.call(NewWorldSportsWindow.prototype,'__shj2026W22Guard')){
      var NWS=NewWorldSportsWindow.prototype;
      NWS.__shj2026W22Guard=true;
      if(typeof NWS.removeEvents==='function'){
        var origNwsRem=NWS.removeEvents;
        NWS.removeEvents=function(){
          if(window.TimerUtils && TimerUtils.instance && typeof TimerUtils.instance.remove==='function') TimerUtils.instance.remove(this);
          return origNwsRem.apply(this,arguments);
        };
      }
    }
    if(window.AbyssBossWindow && AbyssBossWindow.prototype && !Object.prototype.hasOwnProperty.call(AbyssBossWindow.prototype,'__shj2026W22Guard')){
      var ABW2=AbyssBossWindow.prototype;
      ABW2.__shj2026W22Guard=true;
      if(typeof ABW2.onClick==='function'){
        var origAbwClk=ABW2.onClick;
        ABW2.onClick=function(t){
          if((t==='guwu' || t==='buy' || t==='fight') && !this._data) return;
          return origAbwClk.apply(this,arguments);
        };
      }
    }
    if(window.BlackMarketWindow && BlackMarketWindow.prototype && !Object.prototype.hasOwnProperty.call(BlackMarketWindow.prototype,'__shj2026W22Guard')){
      var BMW=BlackMarketWindow.prototype;
      BMW.__shj2026W22Guard=true;
      if(typeof BMW.updateList==='function'){
        var origBmwList=BMW.updateList;
        BMW.updateList=function(t){
          if(!t || !Array.isArray(t.items)) return;
          return origBmwList.apply(this,arguments);
        };
      }
      if(typeof BMW.updateBar==='function'){
        var origBmwBar=BMW.updateBar;
        BMW.updateBar=function(){
          var e=this.shopId && this.eTabber ? this.shopId[this.eTabber.selectedIndex] : null;
          if(this.convertId && e===this.convertId[0]){
            var cb=window.GameCache && GameCache.ShopCache && GameCache.ShopCache.getConvertBar ? GameCache.ShopCache.getConvertBar() : null;
            if(!cb || !cb.data){
              if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.shopProxy) ProxyManager.instance.shopProxy.reqShopInfo();
              return;
            }
          }
          return origBmwBar.apply(this,arguments);
        };
      }
    }
    if(window.FamilyXianMaiMainWindow && FamilyXianMaiMainWindow.prototype && !Object.prototype.hasOwnProperty.call(FamilyXianMaiMainWindow.prototype,'__shj2026W22Guard')){
      var FXM=FamilyXianMaiMainWindow.prototype;
      FXM.__shj2026W22Guard=true;
      if(typeof FXM.updataView==='function'){
        var origFxmUpd=FXM.updataView;
        FXM.updataView=function(t){
          if(!t || typeof t.message!=='string') return;
          return origFxmUpd.apply(this,arguments);
        };
      }
    }
    if(window.PartnerFetterWindow && PartnerFetterWindow.prototype && !Object.prototype.hasOwnProperty.call(PartnerFetterWindow.prototype,'__shj2026W22Guard')){
      var PFW=PartnerFetterWindow.prototype;
      PFW.__shj2026W22Guard=true;
      if(typeof PFW.initView==='function'){
        var origPfwInit=PFW.initView;
        PFW.initView=function(){
          if(!this.data) return;
          return origPfwInit.apply(this,arguments);
        };
      }
      if(typeof PFW.initData==='function'){
        var origPfwData=PFW.initData;
        PFW.initData=function(){
          var r=origPfwData.apply(this,arguments);
          var px=window.ProxyManager && ProxyManager.instance && ProxyManager.instance.partner;
          if(this.data && this.data.cid!=null && px && typeof px.reqFetterInfo==='function') px.reqFetterInfo(String(this.data.cid));
          return r;
        };
      }
      if(typeof PFW.updateState==='function'){
        PFW.updateState=function(t){
          if(!t || !t.fetter_id || !this.fetterListProvider) return;
          for(var i=0;i<this.fetterListProvider.length;i++){
            var it=this.fetterListProvider.getItemAt(i);
            if(it && String(it.fetter_id)===String(t.fetter_id)){
              it.state='0';
              it.active=true;
              this.fetterListProvider.itemUpdated(it);
              break;
            }
          }
          var px=window.ProxyManager && ProxyManager.instance && ProxyManager.instance.partner;
          if(this.cid!=null && px && typeof px.reqFetterInfo==='function') px.reqFetterInfo(String(this.cid));
        };
      }
    }
    if(window.PartnerFetterItemView && PartnerFetterItemView.prototype && typeof PartnerFetterItemView.prototype.setContentView==='function' && !Object.prototype.hasOwnProperty.call(PartnerFetterItemView.prototype,'__shj2026W22Guard')){
      var PFIV=PartnerFetterItemView.prototype;
      PFIV.__shj2026W22Guard=true;
      var origPfivSet=PFIV.setContentView;
      PFIV.setContentView=function(){
        var d=this.data;
        if(!d || !window.Config || typeof Config.getPartnerFetterConfigById!=='function') return;
        if(d.fetter==null && d.fetter_id!=null) d.fetter=String(d.fetter_id);
        var cfg=Config.getPartnerFetterConfigById(d.fetter);
        if(!cfg) return;
        if(d.active==null) d.active=String(d.state)==='0';
        if(d.lock==null) d.lock=false;
        if(d.fetter_unlock==null) d.fetter_unlock=0;
        if(!Array.isArray(d.partnerList)){
          var owned={}, pl=window.GameCache && GameCache.PartnerCache && GameCache.PartnerCache.partnerLists;
          if(pl){ for(var pk in pl){ var pv=pl[pk]; if(pv && pv.cid!=null) owned[String(pv.cid)]=1; } }
          d.partnerList=(Array.isArray(cfg.fetter)?cfg.fetter:[]).map(function(c){ return !!owned[String(c)]; });
        }
        var needName=cfg.name==null;
        var img=this.imgBg;
        if(img && !Object.prototype.hasOwnProperty.call(img,'__shjW22BgHook')){
          var bgDesc=null, bgProto=Object.getPrototypeOf(img);
          while(bgProto && !bgDesc){ bgDesc=Object.getOwnPropertyDescriptor(bgProto,'source'); bgProto=Object.getPrototypeOf(bgProto); }
          if(bgDesc && typeof bgDesc.set==='function' && typeof bgDesc.get==='function'){
            img.__shjW22BgHook=true;
            Object.defineProperty(img,'source',{configurable:true,enumerable:!!bgDesc.enumerable,
              get:function(){ return bgDesc.get.call(this); },
              set:function(v){
                if((v==='jiban_unlock_bg' || v==='jiban_lock_bg') && !(window.RES && typeof RES.hasRes==='function' && RES.hasRes(v))) v=null;
                bgDesc.set.call(this,v);
              }});
          }
        }
        var grp=this.groupPartner;
        if(grp && typeof grp.getChildAt==='function'){
          var nKids=typeof grp.numChildren==='number' ? Math.min(grp.numChildren,5) : 5;
          for(var gi=0;gi<nKids;gi++){
            var kid=grp.getChildAt(gi);
            if(kid && typeof kid.setData==='function' && !Object.prototype.hasOwnProperty.call(kid,'__shjW22IconHook')){
              kid.__shjW22IconHook=true;
              (function(k, origKidSet){
                k.setData=function(p){
                  if(p && p.cid!=null && p.icon==null){
                    var pcRow=window.Config && typeof Config.getPartnerConfigByKey==='function' ? Config.getPartnerConfigByKey(p.cid) : null;
                    p.icon=(pcRow && pcRow.icon!=null) ? pcRow.icon : p.cid;
                  }
                  return origKidSet.apply(this,arguments);
                };
              })(kid, kid.setData);
            }
          }
        }
        var origGet=Config.getPartnerFetterConfigById;
        if(needName){
          var shim=Object.create(cfg); shim.name='';
          Config.getPartnerFetterConfigById=function(id){ return String(id)===String(d.fetter) ? shim : origGet.apply(this,arguments); };
        }
        var res;
        try{ res=origPfivSet.apply(this,arguments); }
        finally{ if(needName) Config.getPartnerFetterConfigById=origGet; }
        if(needName && this.labName && cfg.fetter_name && window.egret && egret.HtmlTextParser){
          this.labName.textFlow=(new egret.HtmlTextParser).parser(String(cfg.fetter_name));
        }
        if(this.imgBg && (this.imgBg.source==='jiban_unlock_bg' || this.imgBg.source==='jiban_lock_bg') && !(window.RES && typeof RES.hasRes==='function' && RES.hasRes(this.imgBg.source))){
          this.imgBg.source=null;
        }
        return res;
      };
    }
    if(window.CarSkillWindow && CarSkillWindow.prototype && !Object.prototype.hasOwnProperty.call(CarSkillWindow.prototype,'__shj2026W22Guard')){
      var CSW=CarSkillWindow.prototype;
      CSW.__shj2026W22Guard=true;
      if(typeof CSW.updateContent==='function'){
        var origCswUpd=CSW.updateContent;
        CSW.updateContent=function(t){
          var e=window.GameCache && GameCache.RoleCache ? GameCache.RoleCache.domainLevel : 0;
          var sl=window.Config && Config.getCarCurrencyConfigByKey ? Config.getCarCurrencyConfigByKey('skill_list') : null;
          if(!sl || !sl[e]) return;
          return origCswUpd.apply(this,arguments);
        };
      }
    }
    if(window.GodsTempleWindow && GodsTempleWindow.prototype && !Object.prototype.hasOwnProperty.call(GodsTempleWindow.prototype,'__shj2026W22Guard')){
      var GTW=GodsTempleWindow.prototype;
      GTW.__shj2026W22Guard=true;
      if(typeof GTW.updateInfo==='function'){
        var origGtwUpd=GTW.updateInfo;
        GTW.updateInfo=function(t){ if(!t) return; return origGtwUpd.apply(this,arguments); };
      }
    }
    if(window.FlyForceMainWindow && FlyForceMainWindow.prototype && !Object.prototype.hasOwnProperty.call(FlyForceMainWindow.prototype,'__shj2026W22Guard')){
      var FFMW=FlyForceMainWindow.prototype;
      FFMW.__shj2026W22Guard=true;
      if(typeof FFMW.onResInfo==='function'){
        var origFfmwRes=FFMW.onResInfo;
        FFMW.onResInfo=function(t){ if(!t) return; return origFfmwRes.apply(this,arguments); };
      }
      if(typeof FFMW.initView==='function'){
        var origFfmwInit=FFMW.initView;
        FFMW.initView=function(){
          var getter=window.Config && Config.getPromoteCurrencyConfigByKey;
          var pf=null;
          try{ pf=getter ? getter.call(Config,'promote_force') : null; }catch(_){ pf=null; }
          if(!pf || pf.promote_dec_ai) return origFfmwInit.apply(this,arguments);
          var shim=Object.create(pf);
          shim.promote_dec_ai={title:'',message:String(pf.promote_dec||'')};
          Config.getPromoteCurrencyConfigByKey=function(k){ return String(k)==='promote_force' ? shim : getter.apply(this,arguments); };
          try{ return origFfmwInit.apply(this,arguments); }
          finally{ Config.getPromoteCurrencyConfigByKey=getter; }
        };
      }
    }
    if(window.Config && typeof Config.getSystemxianmaizhengduoConfigByKey==='function' && !Config.__shj2026XianmaiCfgGuard){
      Config.__shj2026XianmaiCfgGuard=true;
      var origXmGet=Config.getSystemxianmaizhengduoConfigByKey;
      Config.getSystemxianmaizhengduoConfigByKey=function(k){
        var v;
        try{ v=origXmGet.apply(this,arguments); }catch(_){ v=undefined; }
        if(v==null){
          if(k==='main_interface_dec' || k==='help') return '';
          if(k==='joinfactor') return {familylvl:0,personpower:0};
        }
        return v;
      };
    }
    if(window.FamilyXianMaiMainWindow && FamilyXianMaiMainWindow.prototype && typeof FamilyXianMaiMainWindow.prototype.clickScFn==='function' && !Object.prototype.hasOwnProperty.call(FamilyXianMaiMainWindow.prototype,'__shj2026HelpGuard')){
      var FXM2=FamilyXianMaiMainWindow.prototype;
      FXM2.__shj2026HelpGuard=true;
      var origFxmClk=FXM2.clickScFn;
      FXM2.clickScFn=function(t){
        if(t==='help' && window.Config && typeof Config.getSystemxianmaizhengduoConfigByKey==='function' && !Config.getSystemxianmaizhengduoConfigByKey('help')) return;
        return origFxmClk.apply(this,arguments);
      };
    }
    installWave23Guards();
    installWave24Guards();
    return true;
  }
  var euiKeyAlias={'main2_json.btn_rank':'activity_btn_rank_png'};
  function installEuiBareKeyGuard(){
    if(!window.eui || !eui.Image || !eui.Image.prototype) return false;
    var IP=eui.Image.prototype;
    if(Object.prototype.hasOwnProperty.call(IP,'__shj2026BareKeyGuard')) return true;
    var desc=null, p=IP;
    while(p && !desc){ desc=Object.getOwnPropertyDescriptor(p,'source'); if(!desc) p=Object.getPrototypeOf(p); }
    IP.__shj2026BareKeyGuard=true;
    if(!desc || typeof desc.set!=='function' || typeof desc.get!=='function') return true;
    Object.defineProperty(IP,'source',{configurable:true,enumerable:!!desc.enumerable,
      get:function(){ return desc.get.call(this); },
      set:function(v){
        if(typeof v==='string' && v && window.RES && typeof RES.hasRes==='function' && RES.hasRes('main2_json')){
          if(Object.prototype.hasOwnProperty.call(euiKeyAlias,v) && RES.hasRes(euiKeyAlias[v])){
            v=euiKeyAlias[v];
          }else if(v.indexOf('/')<0 && v.indexOf(':')<0 && !/\.(png|jpe?g|webp|gif|json)$/i.test(v) && !RES.hasRes(v)){
            v=null;
          }
        }
        desc.set.call(this,v);
      }});
    return true;
  }
  function installWave23Guards(){
    function own(p,f){ return Object.prototype.hasOwnProperty.call(p,f); }
    function rmTimers(o){
      if(window.TimerUtils && TimerUtils.instance && typeof TimerUtils.instance.remove==='function'){ try{ TimerUtils.instance.remove(o); }catch(_){} }
    }
    function wrapM(P, name, mk){
      if(P && typeof P[name]==='function'){ P[name]=mk(P[name]); }
    }
    function closeSelf(self){
      setTimeout(function(){
        try{
          if(typeof self.closeView==='function') self.closeView();
          else if(typeof self['return']==='function') self['return']();
        }catch(_){}
      },0);
    }
    if(window.LaboratoryWindow && LaboratoryWindow.prototype && !own(LaboratoryWindow.prototype,'__shj2026W23Guard')){
      var LAB=LaboratoryWindow.prototype;
      LAB.__shj2026W23Guard=true;
      if(typeof LAB.addContent==='function'){
        LAB.addContent=function(list){
          var arr=Array.isArray(list) ? list.slice() : [];
          if(this.listProvider && typeof this.listProvider.replaceAll==='function') this.listProvider.replaceAll(arr);
          else if(window.eui && eui.ArrayCollection){
            this.listProvider=new eui.ArrayCollection(arr);
            if(this.listView) this.listView.dataProvider=this.listProvider;
          }
          if(this.scroller && this.scroller.viewport) this.scroller.viewport.scrollV=0;
        };
      }
      wrapM(LAB,'showPartnerInfo',function(o){ return function(){
        if(this.partnerData && !(window.GlobalUtils && GlobalUtils.getConfigByCid && GlobalUtils.getConfigByCid(this.partnerData.cid))) return;
        return o.apply(this,arguments);
      };});
      wrapM(LAB,'showSXCost',function(o){ return function(){
        if(!this.partnerData || !this.groupPartner || !Array.isArray(this.partnerData.partner_cost) || !Array.isArray(this.partnerData.partner_cost_icon)) return;
        return o.apply(this,arguments);
      };});
      wrapM(LAB,'onTouch',function(o){ return function(t){ if(!t || !t.item) return; return o.apply(this,arguments); };});
      wrapM(LAB,'onChangeType',function(o){ return function(){ if(!this.jsList) return; return o.apply(this,arguments); };});
      wrapM(LAB,'openChoosePartner',function(o){ return function(t){
        if(!this.partnerData || !Array.isArray(this.partnerData.partner_cost) || !this.partnerData.partner_cost[t]) return;
        return o.apply(this,arguments);
      };});
    }
    if(window.MotorcadeMainWindow && MotorcadeMainWindow.prototype && !own(MotorcadeMainWindow.prototype,'__shj2026W23Guard')){
      var MCW=MotorcadeMainWindow.prototype;
      MCW.__shj2026W23Guard=true;
      wrapM(MCW,'removeEvents',function(o){ return function(){
        if(window.TimerUtils && TimerUtils.instance && typeof TimerUtils.instance.remove==='function') TimerUtils.instance.remove(this,this.onEventFrame);
        return o.apply(this,arguments);
      };});
    }
    if(window.KingsChapterWindow && KingsChapterWindow.prototype && !own(KingsChapterWindow.prototype,'__shj2026W23Guard')){
      var KCW=KingsChapterWindow.prototype;
      KCW.__shj2026W23Guard=true;
      wrapM(KCW,'onUpdateData',function(o){ return function(t){
        if(!t || !t.chapter) return;
        var cfg=(window.Config && Config.getKingsConfigByKey) ? (Config.getKingsConfigByKey('chapter')||{}) : {};
        var kept=[], seen={};
        for(var ci in t.chapter){
          var c=t.chapter[ci];
          if(c && c.key!=null && cfg[c.key] && this['eChapter'+c.key]){ kept.push(c); seen[String(c.key)]=1; }
        }
        var temps=[];
        if(this.grpDot && typeof this.grpDot.getChildAt==='function'){
          for(var di=0;di<this.grpDot.numChildren;di++){
            var dot=this.grpDot.getChildAt(di);
            if(!dot) continue;
            var ec=this['eChapter'+dot.name];
            if(!ec){ this['eChapter'+dot.name]={data:{state:0}}; temps.push(dot.name); }
            else if(!ec.data && !seen[String(dot.name)]){ ec.data={cfg:cfg[dot.name],state:0,day:t.day,key:+dot.name}; }
          }
        }
        var pkt={}; for(var pk in t) pkt[pk]=t[pk]; pkt.chapter=kept;
        try{ return o.call(this,pkt); }
        finally{ for(var ti=0;ti<temps.length;ti++) delete this['eChapter'+temps[ti]]; }
      };});
    }
    if(window.PantheonPalaceWindow && PantheonPalaceWindow.prototype && !own(PantheonPalaceWindow.prototype,'__shj2026W23Guard')){
      var PPW=PantheonPalaceWindow.prototype;
      PPW.__shj2026W23Guard=true;
      wrapM(PPW,'onClickFn',function(o){ return function(t){
        if(t==='btnAttr' && (!this.data || !this.data.infos)) return;
        return o.apply(this,arguments);
      };});
      wrapM(PPW,'updateShow',function(o){ return function(t){
        if(!t) return;
        var pkt={}; for(var pk in t) pkt[pk]=t[pk];
        var infos=[];
        for(var ii in (t.infos||{})){ var it=t.infos[ii]; if(it && this['eMod'+it.key]) infos.push(it); }
        pkt.infos=infos;
        var r=o.call(this,pkt);
        this.data=t;
        return r;
      };});
    }
    if(window.FashionInfoWindow && FashionInfoWindow.prototype && !own(FashionInfoWindow.prototype,'__shj2026W23Guard')){
      var FIW=FashionInfoWindow.prototype;
      FIW.__shj2026W23Guard=true;
      wrapM(FIW,'initView',function(o){ return function(){
        if(!this.data || !this.data.vo){
          var fc=window.GameCache && GameCache.FashionCache;
          var ul=(fc && typeof fc.getUnlockList==='function') ? fc.getUnlockList() : null;
          if(Array.isArray(ul) && ul.length){
            if(!this.data) this.data={};
            this.data.vo=ul[0];
          }else{
            closeSelf(this);
            return;
          }
        }
        return o.apply(this,arguments);
      };});
    }
    if(window.MistExploreWindow && MistExploreWindow.prototype && !own(MistExploreWindow.prototype,'__shj2026W23Guard')){
      var MEW=MistExploreWindow.prototype;
      MEW.__shj2026W23Guard=true;
      wrapM(MEW,'initView',function(o){ return function(){
        var d=this.data;
        if(d){
          var td=d.thingData;
          var mc=(td && window.Config && Config.getMistObjTypeConfigByKey) ? Config.getMistObjTypeConfigByKey(td.context) : null;
          if(!mc){
            if(this.labTitle) this.labTitle.text='';
            if(this.labContent) this.labContent.text='';
            if(this.btnExplore) this.btnExplore.visible=false;
            return;
          }
        }
        return o.apply(this,arguments);
      };});
    }
    if(window.DaoGuanMainWindow && DaoGuanMainWindow.prototype && !own(DaoGuanMainWindow.prototype,'__shj2026W23Guard')){
      var DGW=DaoGuanMainWindow.prototype;
      DGW.__shj2026W23Guard=true;
      wrapM(DGW,'initView',function(o){ return function(){
        var dc=window.GameCache && GameCache.DaoGuanCache;
        if(!dc || !dc.daoGuanData) return;
        if(typeof dc.getPointsDataByType==='function' && !dc.getPointsDataByType(dc.daoGuanData.challgetype)) return;
        return o.apply(this,arguments);
      };});
    }
    if(window.FishTankMainWindow && FishTankMainWindow.prototype && !own(FishTankMainWindow.prototype,'__shj2026W23Guard')){
      var FTW=FishTankMainWindow.prototype;
      FTW.__shj2026W23Guard=true;
      wrapM(FTW,'onEtabbarClick',function(o){ return function(t){
        if(!t) return;
        var idx=(t.itemIndex!=null) ? +t.itemIndex : ((t.item && t.item.index!=null) ? +t.item.index : NaN);
        if(!(idx===0 || idx===1 || idx===2)) return;
        if(t.itemIndex==null) t={itemIndex:idx,item:t.item};
        return o.call(this,t);
      };});
    }
    if(window.CoupleMainWindow && CoupleMainWindow.prototype && !own(CoupleMainWindow.prototype,'__shj2026W23Guard')){
      var CMW=CoupleMainWindow.prototype;
      CMW.__shj2026W23Guard=true;
      var cpCfgOk=function(cd){
        return !!(cd && window.Config && Config.getCouplessConfigByKey && Config.getCouplessConfigByKey(cd.same_id+cd.star));
      };
      wrapM(CMW,'removeEvents',function(o){ return function(){ rmTimers(this); return o.apply(this,arguments); };});
      wrapM(CMW,'setChoose',function(o){ return function(t){ if(!t || !t.data) return; return o.apply(this,arguments); };});
      wrapM(CMW,'updataSkin',function(o){ return function(){
        var xc=window.GameCache && GameCache.XianLvCache;
        var info=xc && xc.coupleInfoData;
        if(!info || !Array.isArray(info.skin_list)) return;
        if(xc.coupleTeamData==null && !this.currChooseData && !(this.data && this.data.same_id)){
          var prevTeam=xc.coupleTeamData;
          xc.coupleTeamData=[];
          try{ return o.apply(this,arguments); }
          finally{ xc.coupleTeamData=prevTeam; }
        }
        return o.apply(this,arguments);
      };});
      wrapM(CMW,'updataView',function(o){ return function(){ if(!cpCfgOk(this.currChooseData)) return; return o.apply(this,arguments); };});
      wrapM(CMW,'showFullImg',function(o){ return function(k){
        if(!(window.Config && Config.getCouplessConfigByKey && Config.getCouplessConfigByKey(k))) return;
        return o.apply(this,arguments);
      };});
      wrapM(CMW,'updateBgImg',function(o){ return function(t){
        if(t!=null && !this.currChooseData){ if(this.imgBg) this.imgBg.source='couple_bg_sm'+t+'_jpg'; return; }
        return o.apply(this,arguments);
      };});
      wrapM(CMW,'updateScore',function(o){ return function(){
        if(!this.currChooseData){ if(this.blCost) this.blCost.text='0'; return; }
        return o.apply(this,arguments);
      };});
      wrapM(CMW,'showTips',function(o){ return function(){
        if(this.skin_id && (!Array.isArray(this.tipDec) || !this.tipDec.length)) return;
        return o.apply(this,arguments);
      };});
      wrapM(CMW,'onClick',function(o){ return function(t){
        if(!this.currChooseData && t!=='gallery' && t!=='buzhen' && t!=='chuangong') return;
        if(t==='skin' && !(Array.isArray(this.skinCost) && this.skinCost[0])) return;
        return o.apply(this,arguments);
      };});
    }
    if(window.TreasuresWindow && TreasuresWindow.prototype && !own(TreasuresWindow.prototype,'__shj2026W23Guard')){
      var TRW=TreasuresWindow.prototype;
      TRW.__shj2026W23Guard=true;
      wrapM(TRW,'removeEvents',function(o){ return function(){ rmTimers(this); return o.apply(this,arguments); };});
      wrapM(TRW,'updateList',function(o){ return function(){ if(!this.currType) return; return o.apply(this,arguments); };});
      wrapM(TRW,'onTouchAtlas',function(o){ return function(){ if(!this.atlas) return; return o.apply(this,arguments); };});
      wrapM(TRW,'updateAtlasView',function(o){ return function(t){ if(!t) return; return o.apply(this,arguments); };});
      wrapM(TRW,'onTabBarTap',function(o){ return function(t){
        if(!t || !t.item || !this.baseCfg || !this.baseCfg[t.item.text]) return;
        return o.apply(this,arguments);
      };});
    }
    if(window.ShenBingTuJianWindow && ShenBingTuJianWindow.prototype && !own(ShenBingTuJianWindow.prototype,'__shj2026W23Guard')){
      var SBT=ShenBingTuJianWindow.prototype;
      SBT.__shj2026W23Guard=true;
      var sbc=function(){ return window.GameCache && GameCache.ShenBingCache; };
      var dsc=function(k){ return (window.Config && Config.getDivineSoldiersConfig) ? Config.getDivineSoldiersConfig(k) : null; };
      wrapM(SBT,'updateView',function(o){ return function(){ var c=sbc(); if(!c || !c.sbInfoData) return; return o.apply(this,arguments); };});
      wrapM(SBT,'canStar',function(o){ return function(t){ var st=dsc('star'); if(!t || !st || !st[t.cid]) return false; return o.apply(this,arguments); };});
      wrapM(SBT,'canUpLv',function(o){ return function(t){
        var st=dsc('star'), lv=dsc('level');
        if(!t || !st || !st[t.cid] || !lv || !lv[t.level]) return false;
        return o.apply(this,arguments);
      };});
      wrapM(SBT,'updateTuJian',function(o){ return function(){
        var c=sbc();
        if(!this.config || !c || !this.config[c.tujianLevel||1]) return;
        return o.apply(this,arguments);
      };});
      wrapM(SBT,'updateYuXi',function(o){ return function(){ var c=sbc(); if(!c || !c.shenbingGallery) return; return o.apply(this,arguments); };});
    }
    if(window.PersonalDressWindow && PersonalDressWindow.prototype && !own(PersonalDressWindow.prototype,'__shj2026W23Guard')){
      var PDW=PersonalDressWindow.prototype;
      PDW.__shj2026W23Guard=true;
      var pdGetters={2:'getHeadFrameConfig',3:'getVisualizeConfig',4:'getTitleConfig',5:'getTalkframeConfig',6:'getMainlookConfig'};
      wrapM(PDW,'update',function(o){ return function(t){
        if(!t) return;
        var pkt={}; for(var pk in t) pkt[pk]=t[pk];
        var hl=Array.isArray(t.head_list) ? t.head_list : [];
        var g=pdGetters[t.type];
        var tbl=(g && window.Config && typeof Config[g]==='function') ? Config[g]() : null;
        pkt.head_list=tbl ? hl.filter(function(h){ return h && h.key!=null && tbl[h.key]; }) : hl.filter(function(h){ return !!h; });
        return o.call(this,pkt);
      };});
      wrapM(PDW,'onItemMainClickHandler',function(o){ return function(t){
        if(!t || !t.item || !t.item.config){
          this.itemConf=null;
          if(typeof this.showhideUpStarBtn==='function') this.showhideUpStarBtn(false);
          return;
        }
        return o.apply(this,arguments);
      };});
      wrapM(PDW,'updateUse',function(o){ return function(t){ if(!t || !this.lists || !this.lists[t.type-1]) return; return o.apply(this,arguments); };});
      wrapM(PDW,'updateDataFun',function(o){ return function(){
        var rc=(window.Config && Config.getRoleConfig) ? Config.getRoleConfig('show') : null;
        var rcache=window.GameCache && GameCache.RoleCache;
        if(!this.heroType || !rc || !rc[this.heroType] || !rcache || !rcache.show_role_skin) return;
        return o.apply(this,arguments);
      };});
      wrapM(PDW,'updateViewFun',function(o){ return function(t){
        if(t && (!t.upstarCfg || (!t.unlock && !(Array.isArray(t.upstarCfg.unloc_cost) && Array.isArray(t.upstarCfg.unloc_cost[0]))))) return o.call(this,null);
        return o.apply(this,arguments);
      };});
      wrapM(PDW,'updateSkin',function(o){ return function(){
        var rcache=window.GameCache && GameCache.RoleCache;
        if(!rcache || !rcache.show_role_skin) return;
        return o.apply(this,arguments);
      };});
      wrapM(PDW,'setByView',function(o){ return function(){
        if(!this.itemConf) return;
        var cf=this.itemConf.config;
        if(cf && cf.variation && !(window.Config && Config.getVisualizeConfigById && Config.getVisualizeConfigById(this.itemConf.cid))){
          if(this.by_group) this.by_group.visible=false;
          return;
        }
        return o.apply(this,arguments);
      };});
    }
    return true;
  }
  function installWave24Guards(){
    function own(p,f){ return Object.prototype.hasOwnProperty.call(p,f); }
    function wrapM(P, name, mk){ if(P && typeof P[name]==='function'){ P[name]=mk(P[name]); } }
    function rmTimers(o){
      if(window.TimerUtils && TimerUtils.instance && typeof TimerUtils.instance.remove==='function'){ try{ TimerUtils.instance.remove(o); }catch(_){} }
    }
    function rmTw(ctx, node){
      if(ctx && node && typeof ctx.removeTween==='function'){ try{ ctx.removeTween(node); }catch(_){} }
      if(window.egret && egret.Tween && typeof egret.Tween.removeTweens==='function' && node){ try{ egret.Tween.removeTweens(node); }catch(_){} }
    }
    if(window.BullringShenQiWindow && BullringShenQiWindow.prototype && !own(BullringShenQiWindow.prototype,'__shj2026W24Guard')){
      var BSQ=BullringShenQiWindow.prototype;
      BSQ.__shj2026W24Guard=true;
      wrapM(BSQ,'updateData',function(o){ return function(){
        if(!this.data && window.GameCache && GameCache.BullringCache && typeof GameCache.BullringCache.getShenqiList==='function'){
          var lst=GameCache.BullringCache.getShenqiList(true);
          if(Array.isArray(lst) && lst.length) this.data=lst[0];
        }
        if(!this.data || !this.data.vo || !this.data.config) return;
        return o.apply(this,arguments);
      };});
      wrapM(BSQ,'updateView',function(o){ return function(t){
        if(!t || !t.vo || !t.config) return;
        if(window.Config && typeof Config.getSkillConfigByKey==='function' && !Config.getSkillConfigByKey(t.config.skill_id)) return;
        return o.apply(this,arguments);
      };});
      wrapM(BSQ,'setProperty',function(o){ return function(t){
        if(!t || !t.vo || !t.config) return;
        if(window.Config && typeof Config.getArtifactLevelConfigByKey==='function' && !Config.getArtifactLevelConfigByKey(t.vo.level)) return;
        return o.apply(this,arguments);
      };});
      wrapM(BSQ,'onClick',function(o){ return function(){
        if(!this.shenqiList && window.GameCache && GameCache.BullringCache && typeof GameCache.BullringCache.getShenqiList==='function'){
          this.shenqiList=GameCache.BullringCache.getShenqiList(true);
        }
        if(!Array.isArray(this.shenqiList) || !this.shenqiList.length || !this.data) return;
        return o.apply(this,arguments);
      };});
    }
    if(window.Kf3v3ChallgeMesWindow && Kf3v3ChallgeMesWindow.prototype && !own(Kf3v3ChallgeMesWindow.prototype,'__shj2026W24Guard')){
      var KF3=Kf3v3ChallgeMesWindow.prototype;
      KF3.__shj2026W24Guard=true;
      wrapM(KF3,'initData',function(o){ return function(){
        var emy=this.data && this.data.emyDatas;
        if(!emy || !Array.isArray(emy.teams) || !emy.teams.length || !emy.teams[0] || !emy.teams[0].players){
          var px=window.ProxyManager && ProxyManager.instance && ProxyManager.instance.kF3v3Proxy;
          if(px && typeof px.reqKF3v3ZuDuiData==='function') px.reqKF3v3ZuDuiData(3);
          return;
        }
        return o.apply(this,arguments);
      };});
      wrapM(KF3,'updataView',function(o){ return function(t){
        if(!t || t.index!==2) return;
        var e=t.data && Array.isArray(t.data.lists) ? t.data.lists[0] : null;
        if(!e || !Array.isArray(e.teams) || !e.teams.length || !e.teams[0] || !e.teams[0].players) return;
        return o.apply(this,arguments);
      };});
      wrapM(KF3,'clickFn',function(o){ return function(t){
        if(t==='challge' && (!this.data || !this.data.emyDatas)) return;
        if((t==='up' || t==='down') && (!Array.isArray(this.setIndexArr) || this.setIndexArr.length<3 || !Array.isArray(this.baoPlayerArr) || this.baoPlayerArr.length<3)) return;
        return o.apply(this,arguments);
      };});
      wrapM(KF3,'removeEvents',function(o){ return function(){
        if(window.DisplayUtils && typeof DisplayUtils.clearItem==='function'){
          var gs=[this.emy_group0,this.emy_group1,this.emy_group2,this.my_group0,this.my_group1,this.my_group2];
          for(var gi=0;gi<gs.length;gi++) if(gs[gi]) try{ DisplayUtils.clearItem(gs[gi]); }catch(_){}
        }
        return o.apply(this,arguments);
      };});
    }
    if(window.PartnerTalentBranchWindow && PartnerTalentBranchWindow.prototype && !own(PartnerTalentBranchWindow.prototype,'__shj2026W24Guard')){
      var PTB=PartnerTalentBranchWindow.prototype;
      PTB.__shj2026W24Guard=true;
      wrapM(PTB,'initView',function(o){ return function(){
        if((!this.data || !this.data.partner) && window.GameCache && GameCache.PartnerCache && Array.isArray(GameCache.PartnerCache.partnerLists) && GameCache.PartnerCache.partnerLists.length){
          var p0=GameCache.PartnerCache.partnerLists[0];
          this.data={partner:p0,type:2,curId:'1',star:p0.star||1};
        }
        if(!this.data || !this.data.partner) return;
        return o.apply(this,arguments);
      };});
      wrapM(PTB,'update',function(o){ return function(){ if(!this.data || !this.data.partner) return; return o.apply(this,arguments); };});
      wrapM(PTB,'showTalencChangeCost',function(o){ return function(){
        if(!this.data) return;
        var st=window.Config && Config.getPartnerTalenStarUpConfig ? Config.getPartnerTalenStarUpConfig(this.data.star) : null;
        if(!st) return;
        return o.apply(this,arguments);
      };});
      wrapM(PTB,'onChangeItem',function(o){ return function(t){
        if(!t || !t.item || !this.talentConfig) return;
        var tc=this.talentConfig[t.item.id];
        if(!tc) return;
        var sl=Array.isArray(tc.skill_list) ? tc.skill_list : [];
        if(window.GlobalUtils && typeof GlobalUtils.getConfigByCid==='function' && sl.some(function(cid){ return !GlobalUtils.getConfigByCid(cid); })){
          var clean=sl.filter(function(cid){ return !!GlobalUtils.getConfigByCid(cid); });
          var origSl=tc.skill_list;
          tc.skill_list=clean;
          try{ return o.apply(this,arguments); }
          finally{ tc.skill_list=origSl; }
        }
        return o.apply(this,arguments);
      };});
      wrapM(PTB,'removeEvents',function(o){ return function(){
        var btns=[this.btnUnlock,this.btnLeft,this.btnRight];
        for(var bi=0;bi<btns.length;bi++) if(btns[bi] && typeof btns[bi].removeClickListener==='function') try{ btns[bi].removeClickListener(); }catch(_){}
        return o.apply(this,arguments);
      };});
    }
    if(window.FriendFightMainWindow && FriendFightMainWindow.prototype && !own(FriendFightMainWindow.prototype,'__shj2026W24Guard')){
      var FFM=FriendFightMainWindow.prototype;
      FFM.__shj2026W24Guard=true;
      wrapM(FFM,'removeEvents',function(o){ return function(){ rmTimers(this); return o.apply(this,arguments); };});
      wrapM(FFM,'onUpdateTime',function(o){ return function(){ if(this.time<=0 && !this.roomInfo){ rmTimers(this); return; } return o.apply(this,arguments); };});
      wrapM(FFM,'onClickFn',function(o){ return function(t){
        if(!this.roomInfo && (t==='btnShare'||t==='btnOutRoom'||t==='btnOpenRoom'||t==='btnDelect')) return;
        return o.apply(this,arguments);
      };});
    }
    if(window.DayFbNewWindow && DayFbNewWindow.prototype && !own(DayFbNewWindow.prototype,'__shj2026W24Guard')){
      var DFN=DayFbNewWindow.prototype;
      DFN.__shj2026W24Guard=true;
      wrapM(DFN,'removeEvents',function(o){ return function(){ rmTimers(this); return o.apply(this,arguments); };});
      wrapM(DFN,'onSelectTab',function(o){ return function(t){ if(!t || !Array.isArray(this.dayData) || !this.dayData[t.itemIndex]) return; return o.apply(this,arguments); };});
      wrapM(DFN,'updateView',function(o){ return function(t){ if(!Array.isArray(this.dayData) || !this.dayData[t]) return; return o.apply(this,arguments); };});
      wrapM(DFN,'updateAward',function(o){ return function(){ if(!Array.isArray(this.dayData) || !this.dayData[this.currTabIdx] || !this.dayData[this.currTabIdx].CData) return; return o.apply(this,arguments); };});
      wrapM(DFN,'onClick',function(o){ return function(t){ if(t==='sd' && !Array.isArray(this.dayData)) return; return o.apply(this,arguments); };});
    }
    if(window.BossAttackWindow && BossAttackWindow.prototype && !own(BossAttackWindow.prototype,'__shj2026W24Guard')){
      var BAW=BossAttackWindow.prototype;
      BAW.__shj2026W24Guard=true;
      wrapM(BAW,'removeEvents',function(o){ return function(){ rmTimers(this); return o.apply(this,arguments); };});
      wrapM(BAW,'updateView',function(o){ return function(t){
        if(!t) return;
        var cfg=window.Config && Config.getBossAttackConfig ? Config.getBossAttackConfig() : null;
        var bid=cfg && cfg.boss_model ? cfg.boss_model[t.boss] : null;
        if(!bid || !(window.GlobalUtils && GlobalUtils.getConfigByCid && GlobalUtils.getConfigByCid(bid))) return;
        return o.apply(this,arguments);
      };});
      wrapM(BAW,'refreshDelay',function(o){ return function(){ if(this.leftTime>=0 && !this.data){ rmTimers(this); return; } return o.apply(this,arguments); };});
      wrapM(BAW,'onClick',function(o){ return function(t){ if(t==='award' && !this.data) return; return o.apply(this,arguments); };});
    }
    if(window.ShenQiFetterView && ShenQiFetterView.prototype && !own(ShenQiFetterView.prototype,'__shj2026W24Guard')){
      var SQF=ShenQiFetterView.prototype;
      SQF.__shj2026W24Guard=true;
      wrapM(SQF,'setView',function(o){ return function(t){
        if(!t) t={};
        if(!Array.isArray(t.process_id)) t={process_id:[],sqfetter:t.sqfetter||[],property:t.property||[]};
        return o.call(this,t);
      };});
      wrapM(SQF,'getProcessData',function(o){ return function(t){
        if(t && Array.isArray(t.process_id) && window.Config && typeof Config.getArtifactConfigByKey==='function'){
          var clean=t.process_id.filter(function(id){ return !!Config.getArtifactConfigByKey(id); });
          if(clean.length!==t.process_id.length){ var c={}; for(var k in t) c[k]=t[k]; c.process_id=clean; return o.call(this,c); }
        }
        return o.apply(this,arguments);
      };});
      wrapM(SQF,'getsqfetter',function(o){ return function(t){
        if(t && Array.isArray(t.sqfetter) && window.Config && typeof Config.getArtifactConfigByKey==='function'){
          var clean=[];
          for(var i=0;i<t.sqfetter.length;i++){
            var it=t.sqfetter[i];
            if(!it || typeof it.value!=='string') continue;
            var ids=it.value.split('_').filter(function(x){ return !!Config.getArtifactConfigByKey(x); });
            if(ids.length) clean.push({key:it.key,value:ids.join('_')});
          }
          var c={}; for(var k in t) c[k]=t[k]; c.sqfetter=clean; return o.call(this,c);
        }
        return o.apply(this,arguments);
      };});
      wrapM(SQF,'createList',function(o){ return function(t){ if(!Array.isArray(t) || !t.length || !Array.isArray(t[0])) return; return o.apply(this,arguments); };});
      wrapM(SQF,'onClick',function(o){ return function(){ if(!this.sumData) return; return o.apply(this,arguments); };});
    }
    if(window.GreekEquipMainWindow && GreekEquipMainWindow.prototype && !own(GreekEquipMainWindow.prototype,'__shj2026W24Guard')){
      var GEW=GreekEquipMainWindow.prototype;
      GEW.__shj2026W24Guard=true;
      var geOk=function(obj){ return !!(obj && window.Config && Config.getGodEquipStarConfig && Config.getGodEquipStarConfig()[obj.cid]); };
      wrapM(GEW,'updateView',function(o){ return function(t){ if(!geOk(t)) return; return o.apply(this,arguments); };});
      wrapM(GEW,'onTuJian',function(o){ return function(t){ if(!geOk(t)) return; return o.apply(this,arguments); };});
      wrapM(GEW,'onUp',function(o){ return function(){ if(!geOk(this.info) || !this.cfgUp || !this.cfgUp[this.info.level]) return; return o.apply(this,arguments); };});
      wrapM(GEW,'onStar',function(o){ return function(){ if(!geOk(this.info)) return; return o.apply(this,arguments); };});
      wrapM(GEW,'onClickFn',function(o){ return function(t){
        if((t==='star'||t==='up'||t==='up_all') && !geOk(this.info)) return;
        if((t==='up'||t==='up_all') && (!this.cfgUp || !this.cfgUp[this.info.level])) return;
        return o.apply(this,arguments);
      };});
    }
    if(window.BagWindow && BagWindow.prototype && !own(BagWindow.prototype,'__shj2026W24Guard')){
      var BGW=BagWindow.prototype;
      BGW.__shj2026W24Guard=true;
      wrapM(BGW,'removeEvents',function(o){ return function(){
        rmTimers(this);
        rmTw(this,this);
        if(this.eList && Array.isArray(this.eList.$children)){
          for(var i=0;i<this.eList.$children.length;i++) rmTw(this,this.eList.$children[i]);
        }
        return o.apply(this,arguments);
      };});
      wrapM(BGW,'resUseItem',function(o){ return function(t){
        if(t && t.cid && !(window.Config && Config.getItemConfigByKey && Config.getItemConfigByKey(t.cid))) return;
        return o.apply(this,arguments);
      };});
      wrapM(BGW,'updateChip',function(o){ return function(){
        var gc=window.GameCache && GameCache.BagCache;
        if(gc && typeof gc.getItemListByType==='function' && window.Config && typeof Config.getItemConfigByKey==='function' && window.BAG_TYPE){
          var raw=gc.getItemListByType(BAG_TYPE.CHIP)||[];
          if(raw.some(function(x){ return !x || !Config.getItemConfigByKey(x.cid); })){
            var orig=gc.getItemListByType;
            gc.getItemListByType=function(tp){
              var r=orig.apply(this,arguments);
              return tp===BAG_TYPE.CHIP && Array.isArray(r) ? r.filter(function(x){ return x && Config.getItemConfigByKey(x.cid); }) : r;
            };
            try{ return o.apply(this,arguments); } finally{ gc.getItemListByType=orig; }
          }
        }
        return o.apply(this,arguments);
      };});
    }
    if(window.BossAttackAwardWindow && BossAttackAwardWindow.prototype && !own(BossAttackAwardWindow.prototype,'__shj2026W24Guard')){
      var BAA=BossAttackAwardWindow.prototype;
      BAA.__shj2026W24Guard=true;
      wrapM(BAA,'initView',function(o){ return function(){
        var getter=window.Config && Config.getBossAttackConfig;
        if(!getter) return o.apply(this,arguments);
        var cfg=Config.getBossAttackConfig();
        var oLv=(window.GameCache && GameCache.RoleCache && GameCache.RoleCache.force) ? 1 : (window.GlobalVar ? GlobalVar.fsLevel : 0);
        if(!cfg || !oLv || (cfg['family_rank_fs'+(1000+oLv)] && cfg['personal_rank_fs'+(1000+oLv)])) return o.apply(this,arguments);
        var shim=Object.create(cfg);
        var fk='family_rank_fs'+(1000+oLv), pk='personal_rank_fs'+(1000+oLv);
        shim[fk]=cfg[fk] || cfg.family_rank_fs1003 || cfg.family_rank;
        shim[pk]=cfg[pk] || cfg.personal_rank_fs1003 || cfg.personal_rank;
        Config.getBossAttackConfig=function(){ return shim; };
        try{ return o.apply(this,arguments); }
        finally{ Config.getBossAttackConfig=getter; }
      };});
    }
    if(window.FriendWindow && FriendWindow.prototype && !own(FriendWindow.prototype,'__shj2026W24Guard')){
      var FRW=FriendWindow.prototype;
      FRW.__shj2026W24Guard=true;
      wrapM(FRW,'updateInfo',function(o){ return function(t){ if(!t) return; return o.apply(this,arguments); };});
      wrapM(FRW,'updateDelList',function(o){ return function(){ if(!this.itemProvider) return; return o.apply(this,arguments); };});
      wrapM(FRW,'refuseFriend',function(o){ return function(){ if(!this.itemProvider) return; return o.apply(this,arguments); };});
      wrapM(FRW,'changeItem',function(o){ return function(){ if(!this.itemProvider) return; return o.apply(this,arguments); };});
      wrapM(FRW,'updateNum',function(o){ return function(){ if(!this.numConfig) return; return o.apply(this,arguments); };});
      wrapM(FRW,'onClickHandler',function(o){ return function(t){ if(t==='give' && !this.numConfig) return; return o.apply(this,arguments); };});
    }
    if(window.FeiShengEntranceWindow && FeiShengEntranceWindow.prototype && !own(FeiShengEntranceWindow.prototype,'__shj2026W24Guard')){
      var FEW=FeiShengEntranceWindow.prototype;
      FEW.__shj2026W24Guard=true;
      wrapM(FEW,'removeEvents',function(o){ return function(){
        rmTw(this,this); rmTw(this,this.scrTxt); rmTw(this,this.topEffectGroup); rmTw(this,this.bg);
        if(this.topEffect && typeof this.topEffect.removeSelf==='function'){ this.topEffect.removeSelf(); this.topEffect=null; }
        if(this.entranceEffect && typeof this.entranceEffect.removeSelf==='function'){ this.entranceEffect.removeSelf(); this.entranceEffect=null; }
        if(this.lightEffect && typeof this.lightEffect.removeSelf==='function'){ this.lightEffect.removeSelf(); this.lightEffect=null; }
        return o.apply(this,arguments);
      };});
      wrapM(FEW,'setView',function(o){ return function(){
        var e=window.Config && Config.getPromoteCurrencyConfigByKey ? Config.getPromoteCurrencyConfigByKey('promote_launch') : null;
        if(!e || !e[1001]) return;
        return o.apply(this,arguments);
      };});
    }
    if(window.FarmPetMainWindow && FarmPetMainWindow.prototype && !own(FarmPetMainWindow.prototype,'__shj2026W24Guard')){
      var FPW=FarmPetMainWindow.prototype;
      FPW.__shj2026W24Guard=true;
      wrapM(FPW,'removeEvents',function(o){ return function(){
        rmTimers(this);
        if(Array.isArray(this.modelView)){
          for(var i=0;i<this.modelView.length;i++){
            rmTw(this,this.modelView[i]);
            if(this.modelView[i] && typeof this.modelView[i].removeSelf==='function') try{ this.modelView[i].removeSelf(); }catch(_){}
          }
          this.modelView=null;
        }
        if(Array.isArray(this.groupModel)){
          for(var j=0;j<this.groupModel.length;j++) rmTw(this,this.groupModel[j]);
        }
        return o.apply(this,arguments);
      };});
      wrapM(FPW,'onClick',function(o){ return function(t){
        if(t==='attr' && !(window.GameCache && GameCache.FarmCache && GameCache.FarmCache.petInfoData)) return;
        return o.apply(this,arguments);
      };});
    }
    if(window.ChatWindow && ChatWindow.prototype && !own(ChatWindow.prototype,'__shj2026W24Guard')){
      var CHW=ChatWindow.prototype;
      CHW.__shj2026W24Guard=true;
      wrapM(CHW,'removeEvents',function(o){ return function(){
        rmTimers(this); rmTw(this,this); rmTw(this,this.listviewChat); rmTw(this,this.scrollerChat);
        return o.apply(this,arguments);
      };});
      wrapM(CHW,'showTitleEffctByData',function(o){ return function(t){ if(!t) return; return o.apply(this,arguments); };});
      wrapM(CHW,'checkShowWeidu',function(o){ return function(t){ if(t && !t.infos) return; return o.apply(this,arguments); };});
      wrapM(CHW,'showChannelMes',function(o){ return function(t){ if(!t) return; return o.apply(this,arguments); };});
    }
    if(window.EquipHeChengView2 && EquipHeChengView2.prototype && !own(EquipHeChengView2.prototype,'__shj2026W24Guard')){
      var EQ2=EquipHeChengView2.prototype;
      EQ2.__shj2026W24Guard=true;
      wrapM(EQ2,'onMythUpClick',function(o){ return function(){ if(!this.mythItemUp || !this.mythItemUp.data) return; return o.apply(this,arguments); };});
      wrapM(EQ2,'onOneKeyHc',function(o){ return function(){
        if(!this.equipBar || !Array.isArray(this.itemAllList)) return;
        return o.apply(this,arguments);
      };});
    }
    if(window.CarHeChengView2 && CarHeChengView2.prototype && !own(CarHeChengView2.prototype,'__shj2026W24Guard')){
      var CH2=CarHeChengView2.prototype;
      CH2.__shj2026W24Guard=true;
      wrapM(CH2,'onDispose',function(o){ return function(){ rmTimers(this); return o.apply(this,arguments); };});
      wrapM(CH2,'initShow',function(o){ return function(){
        if(this.data==null) this.data=0;
        return o.apply(this,arguments);
      };});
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
                this.dayList=this.dayList||{};
                var currentRows=[];
                for(var dk=1;dk<=7;dk++){
                  var dkStr=String(dk);
                  var dayRaw=decoded[dkStr];
                  if(!dayRaw)continue;
                  this.dayList[dkStr]={};
                  for(var a of StringUtils.strToArray(dayRaw)){
                    var itemRow={id:a[1],tag:a[0],config:this.goalConf[a[1]],remain:a[2],state:Number(a[3]),parms:{act_id:9000301,main_id:this.mainId}};
                    this.dayList[dkStr][itemRow.tag]=this.dayList[dkStr][itemRow.tag]||[];
                    this.dayList[dkStr][itemRow.tag].push(itemRow);
                    if(dk===currentDay && String(itemRow.tag)==='1') currentRows.push(itemRow);
                  }
                }
                if(!currentRows.length && this.dayList[String(currentDay)]){
                  var firstTag=Object.keys(this.dayList[String(currentDay)])[0];
                  if(firstTag) currentRows=this.dayList[String(currentDay)][firstTag]||[];
                }
                this.award={activeCfg:(this.scheConf&&this.scheConf.active)||[],id:9000301,main_id:this.mainId,active:Number(decoded.done||0),getList:activeList};
                this.currDay=currentDay;this.openDay=currentDay;this.currIndex=0;
                if(this.collection&&typeof this.collection.replaceAll==='function')this.collection.replaceAll(currentRows);
                else if(this.list&&this.list.dataProvider&&typeof this.list.dataProvider.replaceAll==='function')this.list.dataProvider.replaceAll(currentRows);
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
  function installModuleLayerGuard(){
    if(!window.ModuleManager || !ModuleManager.prototype) return false;
    var MP=ModuleManager.prototype;
    if(MP.__shj2026ModuleLayerGuard) return true;
    MP.__shj2026ModuleLayerGuard=true;
    var hasWinLayer=function(){
      return !!(window.LayerManager && LayerManager.instance && LayerManager.instance.winLayer);
    };
    if(typeof MP.addMaskShape==='function' && !Object.prototype.hasOwnProperty.call(MP,'__shj2026AddMaskGuard')){
      MP.__shj2026AddMaskGuard=true;
      var origAddMask=MP.addMaskShape;
      MP.addMaskShape=function(){
        if(!hasWinLayer()) return;
        return origAddMask.apply(this,arguments);
      };
    }
    if(typeof MP.open==='function' && !Object.prototype.hasOwnProperty.call(MP,'__shj2026OpenLayerGuard')){
      MP.__shj2026OpenLayerGuard=true;
      var origOpen=MP.open;
      MP.open=function(){
        if(!hasWinLayer()){
          var self=this, args=Array.prototype.slice.call(arguments), tries=0;
          var retryFn=function(){
            if(hasWinLayer()){
              try{ origOpen.apply(self,args); }catch(e){}
              return;
            }
            if(++tries<120) setTimeout(retryFn,50);
          };
          setTimeout(retryFn,50);
          return;
        }
        return origOpen.apply(this,arguments);
      };
    }
    return true;
  }
  function syncGlobalServerId(sidVal){
    var sid=Number(sidVal);
    if(sid>0 && window.GlobalVar){
      GlobalVar.serverId=sid;
      GlobalVar.fsStage=Math.floor(sid/100000);
      GlobalVar.fsLevel=Math.max(0,Math.floor(sid/10000-10));
    }
  }
  function installRoleCacheServerIdGuard(){
    if(window.GameCache && GameCache.RoleCache && GameCache.RoleCache.server_id){
      syncGlobalServerId(GameCache.RoleCache.server_id);
    }
    if(!window.RoleCache || !RoleCache.prototype) return false;
    var RP=RoleCache.prototype;
    if(RP.__shj2026ServerIdGuard) return true;
    RP.__shj2026ServerIdGuard=true;
    var origSetSid=RP.setServerId;
    if(typeof origSetSid==='function'){
      RP.setServerId=function(val){
        var res=origSetSid.apply(this,arguments);
        syncGlobalServerId(this.server_id!=null?this.server_id:val);
        return res;
      };
    }
    return true;
  }
  function installWave17ProtoGuard(){
    var w17Map={'16607':'Req_Mist_CatchInfo','36607':'Res_Mist_CatchInfo','11508':'Req_Feedback','11522':'Req_BindYqsQQ','31522':'Res_BindYqsQQ'};
    var w17ProtoStr=[
      'message Req_Mist_CatchInfo { optional int32 msg = 1; }',
      'message Res_Mist_CatchInfo { optional int32 suc = 1; repeated string infos = 2; }',
      'message Req_Feedback { optional int32 type = 1; optional string content = 2; }',
      'message Req_BindYqsQQ { optional string qq = 1; }',
      'message Res_BindYqsQQ { optional int32 suc = 1; }'
    ].join('\n');
    var w17Names={Req_Mist_CatchInfo:true,Res_Mist_CatchInfo:true,Req_Feedback:true,Req_BindYqsQQ:true,Res_BindYqsQQ:true};
    var fallbackBuilder=null;
    function patchCfg(cfg){
      if(!cfg || typeof cfg!=='object') return;
      for(var k in w17Map){
        if(!cfg[k]) cfg[k]=w17Map[k];
      }
    }
    function buildW17(msgKey, protoFile){
      if(!window.dcodeIO || !dcodeIO.ProtoBuf) return null;
      if(protoFile){
        try{
          var c=typeof protoFile.build==='function' ? protoFile.build(msgKey) : null;
          if(c) return c;
          dcodeIO.ProtoBuf.loadProto(w17ProtoStr, protoFile);
          c=typeof protoFile.build==='function' ? protoFile.build(msgKey) : null;
          if(c) return c;
        }catch(e){}
      }
      try{
        if(!fallbackBuilder) fallbackBuilder=dcodeIO.ProtoBuf.loadProto(w17ProtoStr);
        return fallbackBuilder && typeof fallbackBuilder.build==='function' ? fallbackBuilder.build(msgKey) : null;
      }catch(e2){ return null; }
    }
    if(window.NetControl && NetControl.instance && NetControl.instance.socket && NetControl.instance.socket.msg){
      var liveMsg=NetControl.instance.socket.msg;
      patchCfg(liveMsg.protoConfig);
      if(liveMsg.protoFile) buildW17('Req_Feedback', liveMsg.protoFile);
    }
    if(!window.ByteArrayMsgByProtobuf || !ByteArrayMsgByProtobuf.prototype) return false;
    var BP=ByteArrayMsgByProtobuf.prototype;
    if(BP.__shj2026W17ProtoGuard) return true;
    BP.__shj2026W17ProtoGuard=true;
    var origGetKey=BP.getMsgKey;
    if(typeof origGetKey==='function'){
      BP.getMsgKey=function(cmd){
        patchCfg(this.protoConfig);
        return origGetKey.apply(this,arguments);
      };
    }
    var origGetCls=BP.getMsgClass;
    if(typeof origGetCls==='function'){
      BP.getMsgClass=function(msgKey){
        var cls=null;
        try{ cls=origGetCls.apply(this,arguments); }catch(e){}
        if(!cls && msgKey && w17Names[msgKey]){
          cls=buildW17(msgKey, this.protoFile);
          if(cls){
            if(!this.msgClass) this.msgClass={};
            this.msgClass[msgKey]=cls;
          }
        }
        return cls;
      };
    }
    return true;
  }
  window.__shj2026InstallPartnerVO = installPartnerVO;
  window.__shj2026InstallSevenDayRuntime = installSevenDayRuntime;
  window.__shj2026InstallActivityWindowGuards = installActivityWindowGuards;
  window.__shj2026InstallWave17ProtoGuard = installWave17ProtoGuard;
  window.__shj2026InstallModuleLayerGuard = installModuleLayerGuard;
  window.__shj2026InstallRoleCacheServerIdGuard = installRoleCacheServerIdGuard;
  window.__shj2026InstallActivityUrlGuard = installActivityUrlGuard;
  window.__shj2026InstallDisplayEffectGuard = installDisplayEffectGuard;
  window.__shj2026InstallEuiBareKeyGuard = installEuiBareKeyGuard;
  window.__shj2026InstallWave23Guards = installWave23Guards;
  window.__shj2026InstallWave24Guards = installWave24Guards;
  window.__shj2026InstallConfig = installConfig;
  window.__shj2026InstallPartnerRuntime = installPartnerRuntime;
  if(typeof window!=='undefined' && window.document && typeof setInterval==='function' && !window.__shj2026EarlyBootTimer){
    var _bootAttempts=0;
    window.__shj2026EarlyBootTimer=setInterval(function(){
      _bootAttempts++;
      try{
        if(window.URLManager) installActivityUrlGuard();
        if(window.DisplayUtils) installDisplayEffectGuard();
        if(window.eui && eui.Image) installEuiBareKeyGuard();
        if(window.ModuleManager) installModuleLayerGuard();
        installWave17ProtoGuard();
        installRoleCacheServerIdGuard();
        installActivityWindowGuards();
        installPartnerVO();
        installSevenDayRuntime();
        if(window.GameCache) installPartnerRuntime(GameCache);
        if(window.Config && Config.initSuccess && Config.configMap && Object.keys(Config.configMap).length>=490 && !Config.configMap.__shj2026Compat){
          installConfig(Config.configMap);
          Config.configMap.__shj2026Compat=true;
        }
      }catch(e){}
      if((window.URLManager && URLManager.__mcEffectAliasGuard && URLManager.__dbEffectAliasGuard && URLManager.__shj2026FashionCardGuard && URLManager.__shj2026KingsMapGuard && URLManager.__shj2026SkillImgGuard && URLManager.__shj2026GetFormationURLGuard && URLManager.__shj2026GetShenMoDaoImgUrlGuard && URLManager.__shj2026PartnerFullGuard && URLManager.__shj2026ActionUrlGuard && window.DisplayUtils && DisplayUtils.__shj2026EffectAliasGuard && window.McSprite && McSprite.prototype && McSprite.prototype.__shj2026FashionMcGuard && window.ByteArrayMsgByProtobuf && ByteArrayMsgByProtobuf.prototype && ByteArrayMsgByProtobuf.prototype.__shj2026W17ProtoGuard && window.PantheonPassMod && PantheonPassMod.prototype && PantheonPassMod.prototype.__shj2026PassModGuard && window.FormationWindow && FormationWindow.prototype && FormationWindow.prototype.__shj2026InitDataGuard && window.CoupleShenmoWindow && CoupleShenmoWindow.prototype && CoupleShenmoWindow.prototype.__shj2026DataGuard && window.FszcMapWindow && FszcMapWindow.prototype && FszcMapWindow.prototype.__shj2026InitDataGuard && window.ActivityCalendarWindow && ActivityCalendarWindow.prototype && ActivityCalendarWindow.prototype.__shj2026CalendarGuard && window.PartnerTrainingJCWindow && PartnerTrainingJCWindow.prototype && PartnerTrainingJCWindow.prototype.__shj2026DataGuard && window.ShenMoDaoBossItem && ShenMoDaoBossItem.prototype && ShenMoDaoBossItem.prototype.__shj2026DataGuard && window.LuckyTurningWindow && LuckyTurningWindow.prototype && LuckyTurningWindow.prototype.__shj2026LtGuard && window.RankMainWindow && RankMainWindow.prototype && RankMainWindow.prototype.__shj2026DataGuard && window.BuyVipSecWindow && BuyVipSecWindow.prototype && BuyVipSecWindow.prototype.__shj2026TequanGuard && window.TowerBattleSceneWindow && TowerBattleSceneWindow.prototype && TowerBattleSceneWindow.prototype.__shj2026RemoveEventsGuard && window.HolyBeastMainWindow && HolyBeastMainWindow.prototype && HolyBeastMainWindow.prototype.__shj2026W22Guard && window.SoulMainWindow && SoulMainWindow.prototype && SoulMainWindow.prototype.__shj2026W22Guard && window.HouseTempWindow && HouseTempWindow.prototype && HouseTempWindow.prototype.__shj2026W22Guard && window.TuJianPartnerShowWindow && TuJianPartnerShowWindow.prototype && TuJianPartnerShowWindow.prototype.__shj2026W22Guard && window.BlackMarketWindow && BlackMarketWindow.prototype && BlackMarketWindow.prototype.__shj2026W22Guard && window.LadderRaceWindow && LadderRaceWindow.prototype && LadderRaceWindow.prototype.__shj2026W22Guard && window.LaboratoryWindow && LaboratoryWindow.prototype && LaboratoryWindow.prototype.__shj2026W23Guard && window.MotorcadeMainWindow && MotorcadeMainWindow.prototype && MotorcadeMainWindow.prototype.__shj2026W23Guard && window.BullringShenQiWindow && BullringShenQiWindow.prototype && BullringShenQiWindow.prototype.__shj2026W24Guard && window.ChatWindow && ChatWindow.prototype && ChatWindow.prototype.__shj2026W24Guard && window.eui && eui.Image && eui.Image.prototype && eui.Image.prototype.__shj2026BareKeyGuard && window.ModuleManager && ModuleManager.prototype && ModuleManager.prototype.__shj2026ModuleLayerGuard && window.RoleCache && RoleCache.prototype && RoleCache.prototype.__shj2026ServerIdGuard && window.Config && Config.configMap && Config.configMap.__shj2026Compat) || _bootAttempts>=400){
        clearInterval(window.__shj2026EarlyBootTimer);
      }
    },30);
  }
})();
