# rag.py

from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings, OllamaLLM
from langchain_chroma import Chroma
from langchain_core.prompts import PromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DROITS_ACCES = {
    "employe": ["documents/general"],
    "manager": ["documents/general", "documents/rh"],
    "admin": ["documents/general", "documents/rh", "documents/direction"],
}

def charger_documents(dossiers):
    tous_les_docs = []
    for dossier in dossiers:
        chemin = BASE_DIR / dossier
        try:
            loader = DirectoryLoader(
                str(chemin),
                glob="*.txt",
                loader_cls=TextLoader,
                loader_kwargs={"encoding": "utf-8"}
            )
            docs = loader.load()
            tous_les_docs.extend(docs)
            print(f"Charge : {dossier} ({len(docs)} fichiers)")
        except Exception as e:
            print(f"Erreur {dossier}: {e}")
    return tous_les_docs

def creer_base_vectorielle(documents, profil):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50
    )
    morceaux = splitter.split_documents(documents)
    print(f"{len(morceaux)} morceaux créés")
    embeddings = OllamaEmbeddings(model="nomic-embed-text")
    dossier_base = BASE_DIR / "chroma_db" / profil
    base = Chroma.from_documents(
        documents=morceaux,
        embedding=embeddings,
        persist_directory=str(dossier_base),
        collection_name="documents"
    )
    print("Base vectorielle créée")
    return base

def creer_chatbot(base_vectorielle):
    llm = OllamaLLM(model="mistral", num_gpu=0)
    retriever = base_vectorielle.as_retriever(search_kwargs={"k": 3})

    prompt = PromptTemplate.from_template("""
Tu es un assistant interne d'entreprise.
Réponds uniquement en te basant sur le contexte fourni.
Si tu ne trouves pas la réponse dans le contexte, dis "Je n'ai pas accès à cette information."

Contexte : {context}

Question : {question}

Réponse :""")

    def format_docs(docs):
        return "\n\n".join(doc.page_content for doc in docs)

    chaine = (
        {"context": retriever | format_docs, "question": RunnablePassthrough()}
        | prompt
        | llm
        | StrOutputParser()
    )
    return chaine

def initialiser_chatbot(profil_utilisateur="employe"):
    print(f"Initialisation pour profil : {profil_utilisateur}")
    if profil_utilisateur not in DROITS_ACCES:
        raise ValueError("Profil utilisateur inconnu")
    dossiers = DROITS_ACCES[profil_utilisateur]
    documents = charger_documents(dossiers)
    if not documents:
        print("Aucun document chargé !")
        return None
    base = creer_base_vectorielle(documents, profil_utilisateur)
    chatbot = creer_chatbot(base)
    print("Chatbot prêt !")
    return chatbot