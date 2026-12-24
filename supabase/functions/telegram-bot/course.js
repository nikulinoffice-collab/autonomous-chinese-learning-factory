export const panels = {
    curriculum:'Программа',level:'Ступень',progress:'Прогресс',vocabulary:'Лексика',
    grammar:'Грамматика',characters:'Иероглифы',topics:'Темы',gaps:'Пробелы',
    reviews:'Повторения',next:'Следующая цель',quality:'Проверка качества'
};
const interval=[1,3,7,14,30,60,90,180];
const skill={listening:'аудирование',speaking:'говорение',reading:'чтение',writing:'письмо',translation:'перевод',grammar:'грамматика',integration:'практика',assessment:'контроль'};
export function courseReport(history,cmd){
    const rows=history.map(x=>x.record);
    const course=rows.filter(r=>r.course?.reviewed);
    const next=course.at(-1)?.course.upcoming || {level:1,week:1,domain:'personal life',skill:'listening',lens:'essentials',form:'word order'};
    const mem=new Map(), chars=new Set(), syllables=new Set(), tones=[0,0,0,0,0];
    for(const [i,r] of rows.entries()){
        for(const [z,py] of r.introduced){
            if(!mem.has(z))mem.set(z,{last:i+1,count:0});
            for(const c of z) chars.add(c);
            for(const s of py.split(' ')) syllables.add(s);
        }
        for(const z of new Set(r.active)){
            const v=mem.get(z);
            if(v){v.count++;v.last=i+1;}
        }
        for(const [tone,n] of Object.entries(r.course?.tones||{})) tones[Number(tone)]+=n;
    }
    const due=[...mem.values()].map(v=>v.last+interval[Math.min(v.count,7)]);
    const unseen=[...mem.values()].filter(v=>!v.count).length;
    const level=(next.continuing?'Продолжение · ':'Ступень ')+next.level+' · неделя '+next.week;
    const stage=course.filter(r=>r.course.level===next.level && r.course.continuing===!!next.continuing);
    const goals=new Set(course.map(r=>r.course.goal));
    const grammar=new Set(course.map(r=>r.course.grammar));
    const lines={
        curriculum:[level,'Новые темы · грамматика · практика · контроль','9 ступеней и дальнейшая практика','Следующий навык · '+skill[next.skill]],
        level:[level,'Занятий на ступени · '+stage.length,'Контрольных уроков · '+stage.filter(r=>r.course.kind==='assessment').length,'Внутренняя шкала курса, без сертификации HSK.'],
        progress:['Подтверждено выпусков · '+rows.length,'До STEP 15 · '+(rows.length-course.length),'Целей STEP 15 · '+goals.size,...Object.entries(skill).map(([k,v])=>v+' · '+course.filter(r=>r.course.skill===k).length)],
        vocabulary:['Уникальных единиц · '+mem.size,'Активно повторено · '+(mem.size-unseen),[...mem.keys()].slice(-15).join(' · ')],
        grammar:['Разных формулировок · '+grammar.size,...[...grammar].slice(-6)],
        characters:['Знаков в целевой лексике · '+chars.size,'Слогов с тоном · '+syllables.size,'Тоны STEP 15, включая нейтральный · '+[...tones.slice(1),tones[0]].join(' / '),[...chars].slice(-30).join(' ')],
        topics:['Областей STEP 15 · '+new Set(course.map(r=>r.course.domain)).size,...rows.slice(-8).map(r=>r.topic||'Ранний выпуск')],
        gaps:['Без активного повторения · '+unseen,'Просрочено · '+due.filter(n=>n<=rows.length).length,'Без занятия на ступени · '+(Object.keys(skill).filter(k=>!stage.some(r=>r.course.skill===k)).map(k=>skill[k]).join(', ')||'нет')],
        reviews:['Интервалы в выпусках · '+interval.join(', '),'К следующему уроку с учётом долга · '+due.filter(n=>n<=rows.length+1).length,'В основной очереди до 7 мест за выпуск.'],
        next:['№ '+(rows.length+1)+' · '+level,next.goals?skill[next.skill]+' · '+next.goals.join(' · '):skill[next.skill]+' · '+next.domain+' · '+next.lens, next.rule?'Правило · '+next.rule:next.kind==='practice'||next.kind==='assessment'?'Закрепление недели':next.goals?'Новые слова':'Фокус · '+next.form,'Сценарий создаётся при производстве.'],
        quality:['Независимая проверка STEP 15 · '+course.length,'Повтор идентификаторов · '+(course.length-goals.size),'Нарушений последовательности · '+course.filter((r,i)=>r.course.step!==i).length,'Менее 20 заданий · '+course.filter(r=>!(r.turns>=20)).length]
    };
    return [panels[cmd],...lines[cmd],'Показатели курса не измеряют знания зрителя.'].filter(Boolean).join('\n').slice(0,3700);
}
