"""Train an offline TF-IDF multinomial logistic regression model and build InboxIQ."""
import math, re, csv, json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABELS = ['High', 'Medium', 'Low']

def dataset(name):
    rows = []
    group = None
    for line in (ROOT / name).read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith('['):
            group = LABELS.index(line[1:-1])
        else:
            assert group is not None
            rows.append([line, group])
    return rows

def terms(text):
    words = re.findall('[a-z0-9]+', text.lower())
    return words + [a+' '+b for a,b in zip(words, words[1:])]

def vector(text, vocab):
    weights = {}
    for word,n in Counter(terms(text)).items():
        if word in vocab:
            i, idf = vocab[word]
            weights[i] = (1 + math.log(n)) * idf
    norm = math.sqrt(sum(x*x for x in weights.values())) or 1
    return [(i,w/norm) for i,w in weights.items()] + [(len(vocab), 1)]

def probability(x,W):
    z = [sum(w[i]*v for i,v in x) for w in W]
    p = [math.exp(x-max(z)) for x in z]
    return [x/sum(p) for x in p]

def train(rows):
    df = Counter()
    for text,_ in rows:
        df.update(dict.fromkeys(terms(text),1))
    vocab = {t:[i,1+math.log((1+len(rows))/(1+n))] for i,(t,n) in enumerate(df.items())}
    examples = [(vector(t,vocab),y) for t,y in rows]
    W = [[0.]*(len(vocab)+1) for _ in LABELS]
    # Online softmax gradient steps with L2 shrinkage once each pass.
    import random
    rng = random.Random(91)
    for epoch in range(90):
        rng.shuffle(examples)
        rate = 0.75 / math.sqrt(1+epoch/12)
        for w in W:
            for i in range(len(vocab)):
                w[i] *= 1 - rate*0.04
        for x,y in examples:
            for k,p in enumerate(probability(x,W)):
                error = rate*((k == y)-p)
                for i,v in x:
                    W[k][i] += error*v
    return {'vocab':vocab, 'W':W, 'count':len(rows)}

def evaluate(model, test):
    matrix = [[0]*3 for _ in LABELS]
    results = []
    for text,y in test:
        p = probability(vector(text,model['vocab']),model['W'])
        pred = p.index(max(p))
        matrix[y][pred] += 1
        results.append([text,LABELS[y],LABELS[pred],*p])
    return matrix,results

if __name__ == '__main__':
    trainset = dataset('training.txt') + dataset('additional.txt')

    with (ROOT / 'BINUSIAN-50-Labeled.csv').open(
        encoding='utf-8-sig', newline=''
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            text = row['subject'] + ' ' + row['body']
            label = LABELS.index(row['urgency'])

            trainset.append([text, label])
    test = dataset('holdout.txt')
    assert all(any(label == k for _,label in trainset) for k in range(3))
    all_text = [tuple(terms(t)) for t,y in trainset+test]
    assert len(set(all_text)) == len(all_text), 'Duplicate examples'
    model = train(trainset)
    matrix,results = evaluate(model,test)
    print('Train',len(trainset),'Test',len(test),'Vocabulary',len(model['vocab']))
    print('Rows are actual High, Medium, Low. Columns are predicted in that order.',matrix)
    print('Accuracy',sum(matrix[i][i] for i in range(3))/len(test))
    with (ROOT/'predictions.csv').open('w',newline='',encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['text','actual','predicted','p_high','p_medium','p_low'])
        writer.writerows(results)
    (ROOT/'model.json').write_text(json.dumps(model),encoding='utf-8')
    with (ROOT/'sample.csv').open(encoding='utf-8-sig',newline='') as f:
        samples = list(csv.DictReader(f))
    with (ROOT/'challenge.csv').open(encoding='utf-8-sig',newline='') as f:
        challenge = list(csv.DictReader(f))
    hard = [[r['subject']+' '+r['body'], LABELS.index(r['urgency'])] for r in challenge]
    print('Challenge',evaluate(model,hard)[0])
    # Backend-only distributions do not need the optional offline HTML demo.
    if not all((ROOT / name).is_file() for name in ('template.html', 'app.js')):
        raise SystemExit(0)
    template = (ROOT/'template.html').read_text(encoding='utf-8')
    bundle = json.dumps([model,test,samples,challenge],ensure_ascii=True).replace('<',r'\u003c')
    page = template.replace('/*APP*/',(ROOT/'app.js').read_text(encoding='utf-8')).replace('/*DATA*/',bundle)
    (ROOT/'InboxIQ.html').write_text(page,encoding='utf-8')
