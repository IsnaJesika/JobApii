import pickle

with open('rekomendasi_model.pkl', 'rb') as f:
    obj = pickle.load(f)

print(type(obj))

if isinstance(obj, tuple):
    for item in obj:
        print(type(item))
else:
    print("Isi bukan tuple, tapi:", type(obj))
