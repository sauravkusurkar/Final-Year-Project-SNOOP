import numpy as np
import torch
from PIL import Image
from facenet_pytorch import MTCNN, InceptionResnetV1


class FaceVerifier:
    """Face identity verification using MTCNN + FaceNet."""

    _shared_mtcnn = None
    _shared_facenet = None

    def __init__(self, threshold=0.70):
        self.device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
        self.threshold = threshold

        if FaceVerifier._shared_mtcnn is None:
            FaceVerifier._shared_mtcnn = MTCNN(
                image_size=160,
                margin=20,
                keep_all=False,
                device=self.device
            )
            FaceVerifier._shared_facenet = InceptionResnetV1(
                pretrained="vggface2"
            ).eval().to(self.device)

        self.mtcnn = FaceVerifier._shared_mtcnn
        self.facenet = FaceVerifier._shared_facenet
        self.reference_embedding = None

    def _get_embedding(self, image):
        if image is None:
            return None

        if isinstance(image, np.ndarray):
            if len(image.shape) != 3:
                return None
            image = image[:, :, ::-1]
            image = Image.fromarray(image)
        elif not isinstance(image, Image.Image):
            return None

        face = self.mtcnn(image)
        if face is None:
            return None

        if face.dim() == 3:
            face = face.unsqueeze(0)

        face = face.to(self.device)
        with torch.no_grad():
            embedding = self.facenet(face)

        embedding = embedding / embedding.norm(p=2, dim=1, keepdim=True)
        return embedding.cpu().numpy()[0]

    def register_reference(self, image):
        embedding = self._get_embedding(image)
        if embedding is None:
            self.reference_embedding = None
            return False
        self.reference_embedding = embedding
        return True

    def verify(self, image):
        if self.reference_embedding is None:
            return {
                "verified": False,
                "similarity": 0.0,
                "status": "reference_not_registered"
            }

        live_embedding = self._get_embedding(image)
        if live_embedding is None:
            return {
                "verified": False,
                "similarity": 0.0,
                "status": "face_not_detected"
            }

        similarity = float(np.dot(self.reference_embedding, live_embedding))
        verified = similarity >= self.threshold

        return {
            "verified": verified,
            "similarity": similarity,
            "status": "identity_verified" if verified else "identity_mismatch"
        }
